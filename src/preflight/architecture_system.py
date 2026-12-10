"""Source-grounded application architecture; no runtime/deployment claims."""
import ast
import posixpath
import re
from collections import defaultdict
from pathlib import PurePosixPath
from urllib.parse import urlsplit

LAYERS=[('client','Presentation'),('api','API & entry points'),('service','Application services'),('data','Data & model services'),('external','External integrations')]
CLIENTS={
 'sqlalchemy':('sql','SQL database interface','data'),'sqlmodel':('sql','SQL database interface','data'),
 'sqlite3':('sqlite','SQLite','data'),'psycopg':('postgres','PostgreSQL client','data'),'psycopg2':('postgres','PostgreSQL client','data'),
 'pymongo':('mongo','MongoDB client','data'),'redis':('redis','Redis client','data'),
 'qdrant_client':('qdrant','Qdrant vector store','data'),'chromadb':('chroma','Chroma vector store','data'),'faiss':('faiss','FAISS vector index','data'),
 'google.generativeai':('gemini','Gemini AI client','external'),'google.genai':('gemini','Gemini AI client','external'),
 'openai':('openai','OpenAI-compatible client','external'),'anthropic':('anthropic','Anthropic client','external'),
 'selenium':('browser','Browser automation','external'),'playwright':('browser','Browser automation','external'),
 'supabase':('supabase','Supabase client','external'),'boto3':('aws','AWS SDK','external'),
 'torch':('torch','PyTorch library','data'),'transformers':('transformers','Transformer model library','data'),
 'xgboost':('xgb','XGBoost library','data'),'sklearn':('sklearn','Scikit-learn library','data')}
CODE=('.py','.pyi','.js','.jsx','.ts','.tsx','.mjs','.cjs','.html')
HTTP={'get','post','put','patch','delete','options','head'}
FETCH=re.compile(r'\b(fetch|axios\.(?:get|post|put|patch|delete))\s*\(\s*(["\x27\x60])([^\r\n]*?)\2')
BASE=re.compile(r'\b((?:this\.)?[A-Za-z_$][\w$]*(?:BASE(?:_URL)?|URL|ENDPOINT))\s*=\s*["\x27]([^"\x27\r\n]+)["\x27]',re.I)
SAFE=re.compile(r'^/[A-Za-z0-9_./{}:\-]*

def literal(n):return n.value if isinstance(n,ast.Constant) and isinstance(n.value,str) else None
def kw(n,k):return next((literal(x.value) for x in n.keywords if x.arg==k),None)
def route(raw):
    if not raw or len(raw)>200:return None
    try:p=urlsplit(raw)
    except ValueError:return None
    if p.scheme not in ('','http','https') or p.username or p.password:return None
    return p.path if SAFE.fullmatch(p.path) else None
def join(a,b):return route((a or '').rstrip('/')+'/'+(b or '').lstrip('/'))
def matches(a,b):
    x,y=a.strip('/').split('/'),b.strip('/').split('/')
    return len(x)==len(y) and all(p==q or re.fullmatch(r'\{[^{}]+\}',p) or re.fullmatch(r'\{[^{}]+\}',q) for p,q in zip(x,y))
def excluded(p):
    pp=PurePosixPath(p)
    return bool(set(pp.parts)&{'test','tests','__tests__','docs','examples','.github','scripts','notebooks'}) or pp.name.startswith(('test_','conftest.'))
def title(p):
    pp=PurePosixPath(p);name=pp.stem.replace('_',' ').replace('-',' ')
    return (' / '.join(pp.parts[-2:]) if name in ('main','app','index','server') else name.title())
def system_architecture(snap,graph):
    files={p:t for p,t in {**snap.files,**getattr(snap,'architecture_files',{})}.items() if p.endswith(CODE) and not excluded(p)}
    front=set();routes=[];registered=[];served=[];calls=[];clients=[]
    for p,t in sorted(files.items()):
        if not p.endswith(('.py','.pyi')):
            if p.endswith(('.html','.tsx','.jsx')) or FETCH.search(t) or set(PurePosixPath(p).parts)&{'frontend','web','ui','client','static'}:front.add(p)
            if p.endswith('.html'):
                for src in SCRIPT.findall(t):
                    if src.startswith(('http:','https:','//')):continue
                    dest=posixpath.normpath(posixpath.join(posixpath.dirname(p),src.lstrip('/')))
                    if dest in files:front.add(dest)
            continue
        try:tree=ast.parse(t)
        except (SyntaxError,ValueError,RecursionError):continue
        imports={};prefixes={}
        for n in ast.walk(tree):
            names=[]
            if isinstance(n,ast.Import):names=[a.name for a in n.names]
            elif isinstance(n,ast.ImportFrom) and n.module:
                names=[n.module]
                for a in n.names:
                    dest=graph['refs'].get((p,'py',n.module,a.name),(None,None,None))[0]
                    if dest in files:imports[a.asname or a.name]=(dest,a.name)
            for name in names:
                for prefix,info in CLIENTS.items():
                    if name==prefix or name.startswith(prefix+'.'):clients.append((p,info,n.lineno))
            if isinstance(n,ast.Assign) and isinstance(n.value,ast.Call):
                f=n.value.func;name=f.id if isinstance(f,ast.Name) else f.attr if isinstance(f,ast.Attribute) else ''
                if name in ('APIRouter','Blueprint'):
                    for target in n.targets:
                        if isinstance(target,ast.Name):prefixes[target.id]=kw(n.value,'prefix') or kw(n.value,'url_prefix') or ''
        for n in ast.walk(tree):
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
                for d in n.decorator_list:
                    if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and isinstance(d.func.value,ast.Name) and d.args:
                        method=d.func.attr.lower();path=literal(d.args[0])
                        if path is not None and (method in HTTP or method=='route'):
                            path=join(prefixes.get(d.func.value.id,''),path)
                            if path:
                                handler_calls=[]
                                for call in ast.walk(n):
                                    if not isinstance(call,ast.Call):continue
                                    fn=call.func
                                    ident=fn.id if isinstance(fn,ast.Name) else fn.value.id if isinstance(fn,ast.Attribute) and isinstance(fn.value,ast.Name) else None
                                    if ident in imports:
                                        target=imports[ident][0];symbol=fn.id if isinstance(fn,ast.Name) else ident+'.'+fn.attr
                                        handler_calls.append(dict(target_file=target,symbol=symbol,line=call.lineno))
                                handler_calls.sort(key=lambda x:(x['line'],x['target_file']))
                                routes.append(dict(file=p,line=n.lineno,method=method.upper() if method!='route' else 'ANY',path=path,router=d.func.value.id,handler=n.name,handler_calls=handler_calls[:20]))
            if not isinstance(n,ast.Call):continue
            f=n.func
            if isinstance(f,ast.Attribute) and f.attr in ('include_router','register_blueprint') and n.args and isinstance(n.args[0],ast.Name):
                target=imports.get(n.args[0].id)
                if target:registered.append((p,*target,kw(n,'prefix') or kw(n,'url_prefix') or '',n.lineno))
            if isinstance(f,ast.Attribute) and f.attr=='mount' and n.args and literal(n.args[0]) is not None:served.append((p,n.lineno,'Literal static mount'))
            ident=f.id if isinstance(f,ast.Name) else f.value.id if isinstance(f,ast.Attribute) and isinstance(f.value,ast.Name) else None
            if ident in imports:calls.append((p,imports[ident][0],n.lineno))
    # Route registration prefixes are literal, not guessed. Nested dynamic mounts are outside scope.
    expanded=[]
    for r in routes:
        contexts=[(host,pre,line) for host,dest,name,pre,line in registered if dest==r['file'] and name==r['router']] or [(None,'',None)]
        for host,pre,line in contexts:
            path=join(pre,r['path'])
            if path:expanded.append({**r,'path':path,'registered_by':host,'registration_line':line})
    routes=expanded
    api={r['file'] for r in routes}|{p for p,*_ in registered}|{p for p,*_ in served}
    involved=api|front|{p for p,_,_ in clients}
    for a,b in graph['edges']:
        if a in files and b in files:involved.update((a,b))
    groups=defaultdict(list);role={}
    for p in sorted(involved):
        if p not in files:continue
        parts=PurePosixPath(p).parts
        layer='client' if p in front else 'api' if p in api else 'data' if re.search(r'(?:^|/)(?:db|database|vectorstore|embedder|predictor|models|storage)(?:/|\.py$)',p) else 'service'
        if layer=='client':key=parts[0] if len(parts)>1 else 'root'
        elif layer=='api' and p not in {a for a,*_ in registered}|{a for a,*_ in served}:key=str(PurePosixPath(p).parent) if len(parts)>2 else p
        elif layer in ('service','data') and len(parts)>2:key=str(PurePosixPath(p).parent)
        else:key=p
        groups[layer,key].append(p)
    nodes=[];owner={};edges={}
    for layer,_ in LAYERS:
        entries=sorted([(k,ps) for (l,k),ps in groups.items() if l==layer],key=lambda x:(-len(x[1]),x[0]))
        if len(entries)>6:entries=entries[:5]+[('Other modules',[p for _,ps in entries[5:] for p in ps])]
        for i,(k,ps) in enumerate(entries):
            ident=f'{layer}-{i}';rr=[r for r in routes if r['file'] in ps]
            name='Web interface' if layer=='client' and len(entries)==1 else 'Frontend · '+k if layer=='client' else 'API entry · '+PurePosixPath(ps[0]).name if layer=='api' and any(p in {a for a,*_ in registered}|{a for a,*_ in served} for p in ps) else 'API routes · '+k if layer=='api' and len(ps)>1 else title(ps[0]) if len(ps)==1 else k
            nodes.append(dict(id=ident,label=name,layer=layer,detail=f'{len(rr)} declared routes' if rr else f'{len(ps)} source files',files=ps[:30],file_count=len(ps),evidence_kind='source group',routes=rr[:25]))
            owner.update({p:ident for p in ps})
    def add(a,b,kind,file,line,description):
        if not a or not b or a==b:return
        e=edges.setdefault((a,b,kind),dict(source=a,target=b,kind=kind,count=0,evidence=[]));e['count']+=1
        item=dict(file=file,line=line,description=description)
        if len(e['evidence'])<16 and item not in e['evidence']:e['evidence'].append(item)
    called={(p,d) for p,d,_ in calls}
    for key,(dest,line,_) in graph['refs'].items():
        p=key[0]
        if (p,dest) not in called:add(owner.get(p),owner.get(dest),'imports',p,line,'Resolved local import of '+str(dest))
    for p,d,line in calls:add(owner.get(p),owner.get(d),'calls',p,line,'Call through imported symbol from '+d)
    for p,d,name,pre,line in registered:add(owner.get(p),owner.get(d),'registers routes',p,line,'Literal router registration')
    requests=[];unmatched=[]
    for p in sorted(front):
        if p not in owner:continue
        text=files[p];bases=dict(BASE.findall(text))
        for m in FETCH.finditer(text):
            raw=m.group(3);line=text.count('\n',0,m.start())+1
            if m.group(2)=='\x60':
                unknown=[False]
                def replace(match):
                    expr=match.group(1)
                    if expr in bases:return bases[expr]
                    if re.fullmatch(r'(?:this\.)?[\w$.]+',expr):return '{param}'
                    unknown[0]=True;return ''
                raw=re.sub(r'\$\{([^{}]*)\}',replace,raw)
                if unknown[0] or raw.startswith('{param}'):continue
            path=route(raw)
            if not path:continue
            try:host=urlsplit(raw).hostname
            except ValueError:continue
            if host and host not in ('localhost','127.0.0.1','::1'):continue
            method=m.group(1).split('.')[-1].upper() if m.group(1)!='fetch' else None
            if method is None:
                mm=re.match(r'\s*,\s*\{[\s\S]*?\bmethod\s*:\s*["\x27]([A-Za-z]+)["\x27]',text[m.end():m.end()+240])
                method=mm.group(1).upper() if mm else 'GET'
            candidates=[r for r in routes if matches(path,r['path']) and r['method'] in (method,'ANY')]
            if len(candidates)==1:
                r=candidates[0];add(owner[p],owner.get(r['file']),'HTTP',p,line,f"{r['method']} {r['path']} → {r['file']}:{r['line']}")
                requests.append(dict(file=p,line=line,method=r['method'],path=r['path'],target_file=r['file'],target_line=r['line'],handler=r['handler'],handler_calls=r['handler_calls']))
            else:unmatched.append(dict(file=p,line=line,reason='No unique matching literal route'))
    frontend=[n for n in nodes if n['layer']=='client']
    if len(frontend)==1:
        for p,line,kind in served:add(owner.get(p),frontend[0]['id'],'serves assets',p,line,kind+'; sole frontend group is an inferred association')
    existing={n['id'] for n in nodes}
    for p,(ident,name,layer),line in clients:
        if p not in owner:continue
        target='integration:'+ident
        if target not in existing:
            nodes.append(dict(id=target,label=name,layer=layer,detail='Referenced library/client',files=[],file_count=0,evidence_kind='imported integration; runtime unverified',routes=[]));existing.add(target)
        add(owner[p],target,'uses client',p,line,'Import evidence for '+name)
    nodes.sort(key=lambda n:([k for k,_ in LAYERS].index(n['layer']),n['label']))
    es=sorted(edges.values(),key=lambda e:(e['kind']!='HTTP',e['kind']!='calls',e['source'],e['target']))
    summary=[]
    if frontend:summary.append(f'The code contains {len(frontend)} presentation group(s).')
    if requests:
        summary.append(f'{len(requests)} frontend HTTP requests match declared backend endpoints, including literal router prefixes.')
        first=next((r for r in requests if r['handler_calls']),requests[0])
        sentence=f"For example, the frontend sends {first['method']} {first['path']} to the {first['handler']} handler in {first['target_file']}."
        if first['handler_calls']:
            names=list(dict.fromkeys(c['symbol'] for c in first['handler_calls']))[:4]
            sentence+=' The handler contains calls to '+', '.join(names)+'.'
        summary.append(sentence)
    elif frontend and api:summary.append('Frontend and API candidates are present, but no unique literal HTTP link was established.')
    if routes:summary.append(f'{len(routes)} route declarations were found in application source.')
    if calls:summary.append(f'{len(calls)} calls through imported application symbols were detected.')
    integrations=[n['label'] for n in nodes if n['evidence_kind'].startswith('imported')]
    if integrations:summary.append('Referenced integrations: '+', '.join(integrations)+'. Imports do not confirm deployed or running services.')
    return dict(version=2,layers=[dict(id=k,label=v) for k,v in LAYERS if any(n['layer']==k for n in nodes)],nodes=nodes,edges=es[:100],edge_count=len(es),requests=requests[:100],unmatched_requests=unmatched[:100],routes=routes[:120],summary=' '.join(summary) or 'Not enough indexed source evidence to infer a layered application.',method='Static inference from AST, resolved imports, literal HTTP requests, router registrations and integration imports. Not runtime tracing.',extra_html_files=len(getattr(snap,'architecture_files',{})))
)
SCRIPT=re.compile(r'<script\b[^>]*\bsrc\s*=\s*["\x27]([^"\x27]+)["\x27]',re.I)

def literal(n):return n.value if isinstance(n,ast.Constant) and isinstance(n.value,str) else None
def kw(n,k):return next((literal(x.value) for x in n.keywords if x.arg==k),None)
def route(raw):
    if not raw or len(raw)>200:return None
    try:p=urlsplit(raw)
    except ValueError:return None
    if p.scheme not in ('','http','https') or p.username or p.password:return None
    return p.path if SAFE.fullmatch(p.path) else None
def join(a,b):return route((a or '').rstrip('/')+'/'+(b or '').lstrip('/'))
def matches(a,b):
    x,y=a.strip('/').split('/'),b.strip('/').split('/')
    return len(x)==len(y) and all(p==q or re.fullmatch(r'\{[^{}]+\}',p) or re.fullmatch(r'\{[^{}]+\}',q) for p,q in zip(x,y))
def excluded(p):
    pp=PurePosixPath(p)
    return bool(set(pp.parts)&{'test','tests','__tests__','docs','examples','.github','scripts','notebooks'}) or pp.name.startswith(('test_','conftest.'))
def title(p):
    pp=PurePosixPath(p);name=pp.stem.replace('_',' ').replace('-',' ')
    return (' / '.join(pp.parts[-2:]) if name in ('main','app','index','server') else name.title())
def system_architecture(snap,graph):
    files={p:t for p,t in {**snap.files,**getattr(snap,'architecture_files',{})}.items() if p.endswith(CODE) and not excluded(p)}
    front=set();routes=[];registered=[];served=[];calls=[];clients=[]
    for p,t in sorted(files.items()):
        if not p.endswith(('.py','.pyi')):
            if p.endswith(('.html','.tsx','.jsx')) or FETCH.search(t) or set(PurePosixPath(p).parts)&{'frontend','web','ui','client','static'}:front.add(p)
            continue
        try:tree=ast.parse(t)
        except (SyntaxError,ValueError,RecursionError):continue
        imports={};prefixes={}
        for n in ast.walk(tree):
            names=[]
            if isinstance(n,ast.Import):names=[a.name for a in n.names]
            elif isinstance(n,ast.ImportFrom) and n.module:
                names=[n.module]
                for a in n.names:
                    dest=graph['refs'].get((p,'py',n.module,a.name),(None,None,None))[0]
                    if dest in files:imports[a.asname or a.name]=(dest,a.name)
            for name in names:
                for prefix,info in CLIENTS.items():
                    if name==prefix or name.startswith(prefix+'.'):clients.append((p,info,n.lineno))
            if isinstance(n,ast.Assign) and isinstance(n.value,ast.Call):
                f=n.value.func;name=f.id if isinstance(f,ast.Name) else f.attr if isinstance(f,ast.Attribute) else ''
                if name in ('APIRouter','Blueprint'):
                    for target in n.targets:
                        if isinstance(target,ast.Name):prefixes[target.id]=kw(n.value,'prefix') or kw(n.value,'url_prefix') or ''
        for n in ast.walk(tree):
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
                for d in n.decorator_list:
                    if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and isinstance(d.func.value,ast.Name) and d.args:
                        method=d.func.attr.lower();path=literal(d.args[0])
                        if path is not None and (method in HTTP or method=='route'):
                            path=join(prefixes.get(d.func.value.id,''),path)
                            if path:routes.append(dict(file=p,line=n.lineno,method=method.upper() if method!='route' else 'ANY',path=path,router=d.func.value.id,handler=n.name))
            if not isinstance(n,ast.Call):continue
            f=n.func
            if isinstance(f,ast.Attribute) and f.attr in ('include_router','register_blueprint') and n.args and isinstance(n.args[0],ast.Name):
                target=imports.get(n.args[0].id)
                if target:registered.append((p,*target,kw(n,'prefix') or kw(n,'url_prefix') or '',n.lineno))
            if isinstance(f,ast.Attribute) and f.attr=='mount' and n.args and literal(n.args[0]) is not None:served.append((p,n.lineno,'Literal static mount'))
            ident=f.id if isinstance(f,ast.Name) else f.value.id if isinstance(f,ast.Attribute) and isinstance(f.value,ast.Name) else None
            if ident in imports:calls.append((p,imports[ident][0],n.lineno))
    # Route registration prefixes are literal, not guessed. Nested dynamic mounts are outside scope.
    expanded=[]
    for r in routes:
        contexts=[(host,pre,line) for host,dest,name,pre,line in registered if dest==r['file'] and name==r['router']] or [(None,'',None)]
        for host,pre,line in contexts:
            path=join(pre,r['path'])
            if path:expanded.append({**r,'path':path,'registered_by':host,'registration_line':line})
    routes=expanded
    api={r['file'] for r in routes}|{p for p,*_ in registered}|{p for p,*_ in served}
    involved=api|front|{p for p,_,_ in clients}
    for a,b in graph['edges']:
        if a in files and b in files:involved.update((a,b))
    groups=defaultdict(list);role={}
    for p in sorted(involved):
        if p not in files:continue
        parts=PurePosixPath(p).parts
        layer='client' if p in front else 'api' if p in api else 'data' if re.search(r'(?:^|/)(?:db|database|vectorstore|embedder|predictor|models|storage)(?:/|\.py$)',p) else 'service'
        if layer=='client':key=parts[0] if len(parts)>1 else 'root'
        elif layer=='api' and p not in {a for a,*_ in registered}|{a for a,*_ in served}:key=str(PurePosixPath(p).parent) if len(parts)>2 else p
        elif layer in ('service','data') and len(parts)>2:key=str(PurePosixPath(p).parent)
        else:key=p
        groups[layer,key].append(p)
    nodes=[];owner={};edges={}
    for layer,_ in LAYERS:
        entries=sorted([(k,ps) for (l,k),ps in groups.items() if l==layer],key=lambda x:(-len(x[1]),x[0]))
        if len(entries)>6:entries=entries[:5]+[('Other modules',[p for _,ps in entries[5:] for p in ps])]
        for i,(k,ps) in enumerate(entries):
            ident=f'{layer}-{i}';rr=[r for r in routes if r['file'] in ps]
            name='Web interface' if layer=='client' and len(entries)==1 else 'Frontend · '+k if layer=='client' else 'API entry · '+PurePosixPath(ps[0]).name if layer=='api' and any(p in {a for a,*_ in registered}|{a for a,*_ in served} for p in ps) else 'API routes · '+k if layer=='api' and len(ps)>1 else title(ps[0]) if len(ps)==1 else k
            nodes.append(dict(id=ident,label=name,layer=layer,detail=f'{len(rr)} declared routes' if rr else f'{len(ps)} source files',files=ps[:30],file_count=len(ps),evidence_kind='source group',routes=rr[:25]))
            owner.update({p:ident for p in ps})
    def add(a,b,kind,file,line,description):
        if not a or not b or a==b:return
        e=edges.setdefault((a,b,kind),dict(source=a,target=b,kind=kind,count=0,evidence=[]));e['count']+=1
        item=dict(file=file,line=line,description=description)
        if len(e['evidence'])<16 and item not in e['evidence']:e['evidence'].append(item)
    called={(p,d) for p,d,_ in calls}
    for key,(dest,line,_) in graph['refs'].items():
        p=key[0]
        if (p,dest) not in called:add(owner.get(p),owner.get(dest),'imports',p,line,'Resolved local import of '+str(dest))
    for p,d,line in calls:add(owner.get(p),owner.get(d),'calls',p,line,'Call through imported symbol from '+d)
    for p,d,name,pre,line in registered:add(owner.get(p),owner.get(d),'registers routes',p,line,'Literal router registration')
    requests=[];unmatched=[]
    for p in sorted(front):
        if p not in owner:continue
        text=files[p];bases=dict(BASE.findall(text))
        for m in FETCH.finditer(text):
            raw=m.group(3);line=text.count('\n',0,m.start())+1
            if m.group(2)=='\x60':
                unknown=[False]
                def replace(match):
                    expr=match.group(1)
                    if expr in bases:return bases[expr]
                    if re.fullmatch(r'(?:this\.)?[\w$.]+',expr):return '{param}'
                    unknown[0]=True;return ''
                raw=re.sub(r'\$\{([^{}]*)\}',replace,raw)
                if unknown[0] or raw.startswith('{param}'):continue
            path=route(raw)
            if not path:continue
            try:host=urlsplit(raw).hostname
            except ValueError:continue
            if host and host not in ('localhost','127.0.0.1','::1'):continue
            method=m.group(1).split('.')[-1].upper() if m.group(1)!='fetch' else None
            if method is None:
                mm=re.match(r'\s*,\s*\{[\s\S]*?\bmethod\s*:\s*["\x27]([A-Za-z]+)["\x27]',text[m.end():m.end()+240])
                method=mm.group(1).upper() if mm else 'GET'
            candidates=[r for r in routes if matches(path,r['path']) and r['method'] in (method,'ANY')]
            if len(candidates)==1:
                r=candidates[0];add(owner[p],owner.get(r['file']),'HTTP',p,line,f"{r['method']} {r['path']} → {r['file']}:{r['line']}")
                requests.append(dict(file=p,line=line,method=r['method'],path=r['path'],target_file=r['file'],target_line=r['line']))
            else:unmatched.append(dict(file=p,line=line,reason='No unique matching literal route'))
    frontend=[n for n in nodes if n['layer']=='client']
    if len(frontend)==1:
        for p,line,kind in served:add(owner.get(p),frontend[0]['id'],'serves assets',p,line,kind+'; sole frontend group is an inferred association')
    existing={n['id'] for n in nodes}
    for p,(ident,name,layer),line in clients:
        if p not in owner:continue
        target='integration:'+ident
        if target not in existing:
            nodes.append(dict(id=target,label=name,layer=layer,detail='Referenced library/client',files=[],file_count=0,evidence_kind='imported integration; runtime unverified',routes=[]));existing.add(target)
        add(owner[p],target,'uses client',p,line,'Import evidence for '+name)
    nodes.sort(key=lambda n:([k for k,_ in LAYERS].index(n['layer']),n['label']))
    es=sorted(edges.values(),key=lambda e:(e['kind']!='HTTP',e['kind']!='calls',e['source'],e['target']))
    summary=[]
    if frontend:summary.append(f'The code contains {len(frontend)} presentation group(s).')
    if requests:summary.append(f'{len(requests)} frontend HTTP requests match declared backend endpoints, including literal router prefixes.')
    elif frontend and api:summary.append('Frontend and API candidates are present, but no unique literal HTTP link was established.')
    if routes:summary.append(f'{len(routes)} route declarations were found in application source.')
    if calls:summary.append(f'{len(calls)} calls through imported application symbols were detected.')
    integrations=[n['label'] for n in nodes if n['evidence_kind'].startswith('imported')]
    if integrations:summary.append('Referenced integrations: '+', '.join(integrations)+'. Imports do not confirm deployed or running services.')
    return dict(version=2,layers=[dict(id=k,label=v) for k,v in LAYERS if any(n['layer']==k for n in nodes)],nodes=nodes,edges=es[:100],edge_count=len(es),requests=requests[:100],unmatched_requests=unmatched[:100],routes=routes[:120],summary=' '.join(summary) or 'Not enough indexed source evidence to infer a layered application.',method='Static inference from AST, resolved imports, literal HTTP requests, router registrations and integration imports. Not runtime tracing.',extra_html_files=len(getattr(snap,'architecture_files',{})))
