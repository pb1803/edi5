"""Bounded, read-only repository snapshots and change impact. No repository code is executed."""
from __future__ import annotations
import ast
from collections import defaultdict, deque, Counter
from dataclasses import dataclass, field
from difflib import unified_diff
import hashlib
import io
import json
import posixpath
import re
import stat
import tomllib
import zipfile
from pathlib import PurePosixPath
import yaml

MAX_FILES = 300
MAX_FILE_BYTES = 100_000
MAX_BYTES = 2_000_000
MAX_ARCHIVE_BYTES = 12_000_000
EXCLUDED = {'.git','node_modules','vendor','dist','build','__pycache__','.venv','venv','.next','coverage','target'}
EXTENSIONS = {'.py','.pyi','.js','.jsx','.mjs','.cjs','.ts','.tsx','.json','.toml','.yaml','.yml','.sol','.dart'}
NAMED = {'requirements.txt','Dockerfile','Makefile','Pipfile'}
SECRET = re.compile(r'''(?i)\b(?:api[_-]?key|password|token|secret|private[_-]?key)\s*["']?\s*[:=]\s*["'][^"'\n]{8,}["']|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----''')
MERGE = re.compile(r'^\s*(?:<<<<<<< |=======\s*$|>>>>>>> )')
JS_IMPORT = re.compile(r'''(?:\bfrom\s*|\bimport\s*(?:\(\s*)?|\brequire\s*\(\s*)["']([^"'\n]+)["']''')
JS_EXT = ('.ts','.tsx','.js','.jsx','.mjs','.cjs','.json')

@dataclass
class Snapshot:
    files: dict[str,str]
    inventory: dict[str,str]
    skipped: dict[str,int]
    eligible: int
    architecture_files: dict[str,str] = field(default_factory=dict)
    @property
    def complete(self): return not self.skipped


def safe_path(path):
    if not isinstance(path,str) or not path or len(path)>1024 or '\\' in path or '\x00' in path or path.startswith('/') or re.match(r'^[A-Za-z]:',path): return False
    return all(p not in ('','.', '..') for p in path.split('/'))


def eligible(path):
    p=PurePosixPath(path)
    return safe_path(path) and not (set(p.parts)&EXCLUDED) and (p.suffix.lower() in EXTENSIONS or p.name in NAMED) and p.name not in {'package-lock.json','yarn.lock','pnpm-lock.yaml','poetry.lock'} and not p.name.endswith(('.min.js','.d.ts.map'))


def snapshot(items, *, inventory=None, skipped=None, eligible_count=None):
    """Items are (path,text); paths and bytes are validated, duplicates are rejected."""
    files={}; known={}; omitted=Counter(skipped or {}); total=0; count=0; seen=set()
    for path,text in items:
        if not safe_path(path): raise ValueError('unsafe repository path')
        if path in seen: raise ValueError('duplicate repository path')
        seen.add(path)
        if not eligible(path): continue
        count+=1
        if not isinstance(text,str): raise ValueError('source must be UTF-8 text')
        raw=text.encode('utf-8');known[path]=hashlib.sha256(raw).hexdigest()
        if '\x00' in text: omitted['binary']+=1;continue
        if len(raw)>MAX_FILE_BYTES: omitted['file_size']+=1;continue
        if len(files)>=MAX_FILES: omitted['file_count']+=1;continue
        if total+len(raw)>MAX_BYTES: omitted['total_bytes']+=1;continue
        files[path]=text; total+=len(raw)
    return Snapshot(files,inventory if inventory is not None else known,dict(omitted),eligible_count if eligible_count is not None else count)


def from_zip(raw):
    """Read only supported text entries from GitHub archive; never extract to disk."""
    if len(raw)>MAX_ARCHIVE_BYTES: raise ValueError('compressed archive limit exceeded')
    items=[];inventory={};skipped=Counter();total=0;root=None;count=0;seen=set();html={};html_bytes=0
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        if len(infos)>30_000: raise ValueError('archive entry limit exceeded')
        for info in infos:
            if info.is_dir(): continue
            parts=info.filename.split('/',1)
            if len(parts)!=2 or not parts[0]: raise ValueError('unexpected archive layout')
            if root is None:root=parts[0]
            if root!=parts[0] or not safe_path(parts[1]): raise ValueError('unsafe archive path')
            path=parts[1]
            if path in seen: raise ValueError('duplicate archive path')
            seen.add(path)
            if not eligible(path):
                # Architecture-only HTML: separate small budget, no change to ML diff scope.
                mode=info.external_attr>>16
                if (PurePosixPath(path).suffix.lower()=='.html' and not (set(PurePosixPath(path).parts)&EXCLUDED)
                    and len(html)<24 and info.file_size<=MAX_FILE_BYTES and html_bytes+info.file_size<=300_000
                    and not stat.S_ISLNK(mode) and stat.S_IFMT(mode) in (0,stat.S_IFREG)):
                    try:
                        with z.open(info) as stream:data=stream.read(MAX_FILE_BYTES+1)
                        if len(data)<=MAX_FILE_BYTES:
                            txt=data.decode('utf-8')
                            if '\x00' not in txt:html[path]=txt;html_bytes+=len(data)
                    except (UnicodeDecodeError,RuntimeError,zipfile.BadZipFile):pass
                continue
            count+=1;inventory[path]=f'{info.CRC:08x}:{info.file_size}'
            mode=info.external_attr>>16
            if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0,stat.S_IFREG)):skipped['non_regular']+=1;continue
            if info.file_size>MAX_FILE_BYTES:skipped['file_size']+=1;continue
            if len(items)>=MAX_FILES:skipped['file_count']+=1;continue
            if total+info.file_size>MAX_BYTES:skipped['total_bytes']+=1;continue
            try:
                with z.open(info) as stream: data=stream.read(MAX_FILE_BYTES+1)
                if len(data)>MAX_FILE_BYTES:skipped['file_size']+=1;continue
                text=data.decode('utf-8')
                if '\x00' in text:skipped['binary']+=1;continue
            except (UnicodeDecodeError,RuntimeError,zipfile.BadZipFile):skipped['unreadable']+=1;continue
            items.append((path,text));total+=len(data)
    result=snapshot(items,inventory=inventory,skipped=skipped,eligible_count=count)
    result.architecture_files=html
    return result


def _module_name(path):
    p=path.removesuffix('.pyi').removesuffix('.py').replace('/','.')
    if p.endswith('.__init__'):p=p[:-9]
    return p.removeprefix('src.')


def _modules(files):
    values=defaultdict(list)
    for p in files:
        if p.endswith(('.py','.pyi')):
            for m in {_module_name(p),_module_name(p).removeprefix('lib.')}:
                if m:values[m].append(p)
    return {k:v[0] for k,v in values.items() if len(set(v))==1}


def _resolve_js(path,target,files):
    name=posixpath.normpath(posixpath.join(posixpath.dirname(path),target))
    if not safe_path(name):return None
    choices=[name]+[name+e for e in JS_EXT]+[name+'/index'+e for e in JS_EXT]
    if name.endswith(('.js','.mjs','.cjs')):choices += [name.rsplit('.',1)[0]+e for e in ('.ts','.tsx')]
    return next((p for p in choices if p in files),None)


def _symbols(tree):
    result=set()
    for n in tree.body:
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):result.add(n.name)
        elif isinstance(n,(ast.Import,ast.ImportFrom)):result.update(a.asname or a.name.split('.')[0] for a in n.names if a.name!='*')
        elif isinstance(n,(ast.Assign,ast.AnnAssign)):
            for t in (n.targets if isinstance(n,ast.Assign) else [n.target]):
                if isinstance(t,ast.Name):result.add(t.id)
    return result


def _manifest_index(files):
    """Conservative manifest declarations; only compare dependencies known in the base."""
    python=defaultdict(set); js={}
    def norm(s):return re.sub(r'[-_.]+','-',s.lower())
    def add_py(path,value):
        if isinstance(value,str) and (m:=re.match(r'\s*([A-Za-z0-9_.-]+)',value)):python[norm(m.group(1))].add(path)
    for path,text in files.items():
        try:
            if PurePosixPath(path).name=='requirements.txt':
                for line in text.splitlines():add_py(path,line)
            elif path.endswith('pyproject.toml'):
                d=tomllib.loads(text);project=d.get('project',{});poetry=d.get('tool',{}).get('poetry',{})
                for v in project.get('dependencies',[]):add_py(path,v)
                for group in project.get('optional-dependencies',{}).values():
                    for v in group:add_py(path,v)
                for name in poetry.get('dependencies',{}):add_py(path,name)
            elif path.endswith('package.json'):
                d=json.loads(text);names=set()
                for group in ('dependencies','devDependencies','peerDependencies','optionalDependencies'):
                    if isinstance(d.get(group),dict):names.update(d[group])
                js[path]=names
        except (ValueError,TypeError,AttributeError,RecursionError):continue
    return python,js


def _external_declarations(files,trees,refs,edges):
    python,js=_manifest_index(files); result={}
    aliases={'yaml':'pyyaml','PIL':'pillow','cv2':'opencv-python','dotenv':'python-dotenv','sklearn':'scikit-learn','bs4':'beautifulsoup4'}
    for key,(dest,line,_) in refs.items():
        if key[1]!='py' or dest:continue
        name=key[2].split('.')[0];name=re.sub(r'[-_.]+','-',aliases.get(name,name).lower())
        for manifest in sorted(python.get(name,())):
            result[(key[0],'py',name,manifest)]=line;edges.add((manifest,key[0]))
    for path,text in files.items():
        if not path.endswith(JS_EXT[:-1]):continue
        manifests=[p for p in js if not posixpath.dirname(p) or path.startswith(posixpath.dirname(p)+'/')]
        if not manifests:continue
        manifest=max(manifests,key=len)
        for m in JS_IMPORT.finditer(text):
            target=m.group(1)
            if target.startswith(('.', '/', '#','node:')):continue
            name='/'.join(target.split('/')[:2]) if target.startswith('@') else target.split('/')[0]
            if name in js[manifest]:result[(path,'js',name,manifest)]=text.count('\n',0,m.start())+1;edges.add((manifest,path))
    return result


def exact_renames(base,head):
    """Unambiguous identical-content, same-extension moves in complete snapshots.
    Copies, ambiguous identical files and edited moves are deliberately not inferred.
    """
    if not (base.complete and head.complete):return {}
    removed=defaultdict(list);added=defaultdict(list)
    for path in base.files.keys()-head.inventory.keys():
        removed[(PurePosixPath(path).suffix,hashlib.sha256(base.files[path].encode()).hexdigest())].append(path)
    for path in head.files.keys()-base.inventory.keys():
        added[(PurePosixPath(path).suffix,hashlib.sha256(head.files[path].encode()).hexdigest())].append(path)
    return {a[0]:added[key][0] for key,a in removed.items() if len(a)==1 and len(added.get(key,[]))==1}


def inspect(snap,identity_paths=None):
    identity_paths=identity_paths or {}
    files=snap.files; modules=_modules(files); edges=set(); refs={}; symbols={}; findings=[]; dedup=set(); trees={}
    def add(path,line,rule,severity,stage,message,fix,key=None):
        fp=hashlib.sha256(json.dumps([identity_paths.get(path,path),rule,key or message],ensure_ascii=False).encode()).hexdigest()[:24]
        # Line movement does not create a new finding; multiple occurrences use Counter matching.
        marker=(path,line,rule,fp)
        if marker in dedup:return
        dedup.add(marker);findings.append({'file':path,'line':line,'rule':rule,'severity':severity,'stage':stage,'message':message,'fix':fix,'fingerprint':fp})
    for path,text in files.items():
        for i,line in enumerate(text.splitlines(),1):
            if SECRET.search(line):
                add(path,i,'possible-secret','high','security','Possible hardcoded credential (value redacted).','Remove and rotate real credentials; use a secret manager.',hashlib.sha256(line.strip().encode()).hexdigest())
            if MERGE.search(line):add(path,i,'merge-conflict','high','build','Unresolved merge marker.','Resolve the merge conflict.',line.strip())
        if path.endswith(('.py','.pyi')):
            try:
                tree=ast.parse(text,filename=path);compile(tree,path,'exec');trees[path]=tree;symbols[path]=_symbols(tree)
            except (SyntaxError,ValueError,RecursionError) as exc:
                add(path,getattr(exc,'lineno',None),'python-syntax','high','build','Python source cannot compile.','Correct the indicated syntax.');continue
            for node in ast.walk(tree):
                if isinstance(node,ast.ExceptHandler) and node.type is None:add(path,node.lineno,'bare-except','medium','runtime','Bare exception handler may conceal failures.','Catch expected exception classes.')
                if isinstance(node,ast.Call):
                    fn=node.func; name=(fn.id if isinstance(fn,ast.Name) else fn.attr if isinstance(fn,ast.Attribute) else '')
                    if (isinstance(fn,ast.Attribute) and isinstance(fn.value,ast.Name) and fn.value.id=='os' and name=='system') or any(k.arg=='shell' and isinstance(k.value,ast.Constant) and k.value.value is True for k in node.keywords):add(path,node.lineno,'shell-execution','medium','security','Shell execution requires review.','Use argument arrays and validate untrusted input.')
                    if isinstance(fn,ast.Name) and name in ('eval','exec'):add(path,node.lineno,'dynamic-code','medium','security','Dynamic code execution requires review.','Avoid evaluating untrusted strings.')
        if path.endswith(JS_EXT[:-1]):
            for m in JS_IMPORT.finditer(text):
                target=m.group(1)
                if target.startswith('.'):
                    dest=_resolve_js(path,target,files);line=text.count('\n',0,m.start())+1
                    refs[(path,'js',target)]=(dest,line,None)
                    if dest and dest!=path:edges.add((dest,path))
                    elif snap.complete and not dest and not target.endswith(('.css','.svg','.png','.jpg','.wasm','.vue','.svelte','.scss','.html')):add(path,line,'unresolved-relative-import','medium','build',f'Relative import {target[:150]} does not resolve in supported files.','Verify the relative module path.',target)
            for m in re.finditer(r'\b(?:eval|Function)\s*\(',text):add(path,text.count('\n',0,m.start())+1,'dynamic-code','medium','security','Dynamic JavaScript execution requires review.','Avoid evaluating untrusted strings.')
        if path.endswith('package.json'):
            try:
                doc=json.loads(text)
                if not isinstance(doc,dict):raise ValueError()
                for group in ('dependencies','devDependencies','peerDependencies','optionalDependencies'):
                    if group in doc and (not isinstance(doc[group],dict) or any(not isinstance(v,str) for v in doc[group].values())):add(path,None,'invalid-manifest','high','install',f'{group} must map package names to version strings.','Correct package.json.',group)
            except (ValueError,RecursionError):add(path,None,'invalid-manifest','high','install','package.json is not a valid JSON object.','Correct the package manifest.')
        if path.endswith('pyproject.toml'):
            try:tomllib.loads(text)
            except (ValueError,RecursionError):add(path,None,'invalid-manifest','high','install','pyproject.toml is invalid TOML.','Correct the project manifest.')
        if path.startswith('.github/workflows/') and path.endswith(('.yml','.yaml')):
            try:
                # Limit aliases to reduce pathological expansion; only inspect shallow mappings.
                if len(re.findall(r'(?m)(?:^|\s)[*&][\w-]+',text))>50:raise ValueError('too many YAML anchors')
                doc=yaml.safe_load(text);jobs=doc.get('jobs') if isinstance(doc,dict) else None
                if not isinstance(jobs,dict) or not jobs:raise ValueError('missing jobs')
                needs={}
                for name,job in jobs.items():
                    if not isinstance(name,str) or not isinstance(job,dict):raise ValueError('invalid job')
                    deps=job.get('needs',[]);deps=[deps] if isinstance(deps,str) else deps
                    if not isinstance(deps,list) or any(not isinstance(n,str) or n not in jobs for n in deps):add(path,None,'workflow-needs','high','ci',f'Job {name[:120]} references an invalid dependency.','Reference existing job IDs.',name);continue
                    needs[name]=deps
                # Kahn-like elimination detects cycles without recursion.
                remaining=set(needs)
                while remaining:
                    free={n for n in remaining if not (set(needs[n])&remaining)}
                    if not free:add(path,None,'workflow-cycle','high','ci','Workflow job dependencies contain a cycle.','Remove circular needs references.');break
                    remaining-=free
            except (yaml.YAMLError,ValueError,RecursionError):add(path,None,'workflow-invalid','high','ci','Workflow YAML/jobs configuration is invalid.','Correct workflow YAML and declare valid jobs.')
    for path,tree in trees.items():
        module=_module_name(path);package=module if path.endswith(('/__init__.py','/__init__.pyi')) else module.rpartition('.')[0]
        for node in ast.walk(tree):
            imports=[]
            if isinstance(node,ast.Import):imports=[(a.name,None) for a in node.names]
            elif isinstance(node,ast.ImportFrom):
                base=node.module or ''
                if node.level:
                    parts=package.split('.') if package else []
                    if node.level>len(parts):continue
                    prefix='.'.join(parts[:len(parts)-node.level+1]);base='.'.join(x for x in (prefix,base) if x)
                imports=[(base,a.name) for a in node.names if a.name!='*']
            for target,symbol in imports:
                dest=modules.get(target+'.'+symbol) if symbol else None
                actual_symbol=None if dest else symbol;dest=dest or modules.get(target)
                if not dest and not symbol:dest=modules.get(target.split('.')[0])
                refs[(path,'py',target,symbol)]=(dest,node.lineno,actual_symbol)
                if dest and dest!=path:edges.add((dest,path))
    declarations=_external_declarations(files,trees,refs,edges)
    return {'findings':findings,'edges':edges,'refs':refs,'symbols':symbols,'declarations':declarations}


def compare(base,head):
    a=inspect(base);b=inspect(head)
    changed=sorted(p for p in base.inventory.keys()|head.inventory.keys() if base.inventory.get(p)!=head.inventory.get(p) or (p in base.files and p in head.files and base.files[p]!=head.files[p]))
    changed_set=set(changed);new_extra=[]
    if base.complete and head.complete:
        # Detect broken existing local imports and removal of explicitly imported top-level symbols.
        for key,(old_dest,_,old_symbol) in a['refs'].items():
            if not old_dest or key not in b['refs']:continue
            dest,line,symbol=b['refs'][key];path=key[0]
            if not dest and old_dest not in head.files:
                rule='removed-local-module';message=f'Previously resolved local dependency {old_dest} is missing.'
            elif dest==old_dest and symbol and old_symbol==symbol and symbol in a['symbols'].get(old_dest,set()) and dest in b['symbols'] and symbol not in b['symbols'][dest]:
                rule='removed-imported-symbol';message=f'Imported symbol {symbol} was removed from {dest}.'
            else:continue
            fp=hashlib.sha256(json.dumps([path,rule,key]).encode()).hexdigest()[:24]
            new_extra.append({'file':path,'line':line,'rule':rule,'severity':'high','stage':'build','message':message,'fix':'Restore the dependency/API or update its importers and tests.','fingerprint':fp})
        py_deps,js_deps=_manifest_index(head.files)
        for (path,language,name,manifest),line in a['declarations'].items():
            if path not in head.files or manifest not in changed_set:continue
            if language=='py':
                still_imported=any(k[0]==path and k[1]=='py' and (v[0] is None) and re.sub(r'[-_.]+','-',{'yaml':'pyyaml','PIL':'pillow','cv2':'opencv-python','dotenv':'python-dotenv','sklearn':'scikit-learn','bs4':'beautifulsoup4'}.get(k[2].split('.')[0],k[2].split('.')[0]).lower())==name for k,v in b['refs'].items())
                declared=name in py_deps
            else:
                still_imported=any((('/'.join(m.group(1).split('/')[:2]) if m.group(1).startswith('@') else m.group(1).split('/')[0])==name) for m in JS_IMPORT.finditer(head.files[path]))
                declared=any(name in names for p,names in js_deps.items() if not posixpath.dirname(p) or path.startswith(posixpath.dirname(p)+'/'))
            if still_imported and not declared:
                fp=hashlib.sha256(json.dumps([path,'removed-declared-dependency',name]).encode()).hexdigest()[:24]
                if not any(f['fingerprint']==fp for f in new_extra):new_extra.append({'file':path,'line':line,'rule':'removed-declared-dependency','severity':'medium','stage':'install','message':f'Previously declared package {name} was removed, but an import remains.','fix':'Restore the dependency or update the importer; check alternate manifests.','fingerprint':fp})
    graph=defaultdict(set)
    for dependency,consumer in a['edges']|b['edges']:graph[dependency].add(consumer)
    queue=deque((p,[p]) for p in changed);visited=set(changed);impacts=[]
    while queue:
        p,route=queue.popleft()
        for target in sorted(graph[p]):
            if target in visited:continue
            visited.add(target);chain=route+[target];impacts.append({'file':target,'via':chain,'test':bool(re.search(r'(^|/)(tests?|__tests__)(/|$)|(?:^|/)test_|\.test\.',target))});queue.append((target,chain))
    renames=exact_renames(base,head)
    old_findings=inspect(base,renames)['findings'] if renames else a['findings']
    old=Counter(f['fingerprint'] for f in old_findings);new=[];existing=[]
    for f in b['findings']:
        k=f['fingerprint']
        if old[k]:existing.append(f);old[k]-=1
        else:new.append(f)
    resolved=[]
    for original,matched in zip(a['findings'],old_findings):
        k=matched['fingerprint']
        if old[k]:resolved.append(original);old[k]-=1
    new.extend(new_extra)
    # A finding in an uncovered file is not proven resolved; partial scans are explicitly provisional.
    if not (base.complete and head.complete):
        new=[f for f in new if f['file'] in base.files or f['file'] not in base.inventory]
        resolved=[f for f in resolved if f['file'] in head.files or f['file'] not in head.inventory]
    stats=Counter(f['stage'] for f in new)
    severity=Counter(f['severity'] for f in new)
    # Aggregate static priority, not a calibrated CI failure probability.
    level='High' if severity['high'] else 'Medium' if severity['medium'] else 'Low' if severity['low'] else 'No new findings'
    return {'coverage':{'base':{'indexed':len(base.files),'eligible':base.eligible,'skipped':base.skipped},'head':{'indexed':len(head.files),'eligible':head.eligible,'skipped':head.skipped},'complete_supported_scope':base.complete and head.complete},'renames':[{'from':x,'to':y} for x,y in sorted(renames.items())],'changed_files':changed[:300],'changed_count':len(changed),'impact_paths':impacts[:300],'impacted_count':len(impacts),'dependency_edges':len(b['edges']),'edges':[{'dependency':x,'consumer':y} for x,y in sorted(b['edges'])[:600]],'introduced':new[:200],'pre_existing':existing[:200],'resolved':resolved[:200],'counts':{'introduced':len(new),'pre_existing':len(existing),'resolved':len(resolved)},'stage_counts':dict(stats),'severity_counts':dict(severity),'static_risk':level,'limitations':['Static findings are advisory, not proof of CI failure or security exploit.','Python AST and approximate JS/TS relative imports; dynamic imports, type checking, external dependency vulnerabilities and Solidity semantics are not covered.','Impact paths identify possible dependents, not guaranteed breakage.','Only supported files within explicit scan limits are indexed.']}


def diff_for(base,head,limit=300_000):
    if not (base.complete and head.complete):return None
    chunks=[];size=0
    for path in sorted(base.files.keys()|head.files.keys()):
        old=base.files.get(path,'');new=head.files.get(path,'')
        if old==new:continue
        piece=f'diff --git a/{path} b/{path}\n'+'\n'.join(unified_diff(old.splitlines(),new.splitlines(),fromfile='a/'+path,tofile='b/'+path,lineterm=''))+'\n'
        size+=len(piece)
        if size>limit:return None
        chunks.append(piece)
    return ''.join(chunks)
