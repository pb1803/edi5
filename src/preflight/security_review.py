"""Conservative security review hints, separate from learned CI-context features.
No code execution, network calls, credential values, or claims of exploitability.
"""
import ast, re, hashlib
from collections import Counter
from pathlib import PurePosixPath

RULES={
    'solidity-tx-origin':('high','tx.origin authorization may be unsafe.','Prefer msg.sender and review authorization boundaries.'),
    'solidity-delegatecall':('medium','Low-level delegatecall requires review.','Verify target trust, storage layout and access control.'),
    'solidity-selfdestruct':('medium','SELFDESTRUCT semantics and privileged access require review.','Review chain semantics and restrict privileged operations.'),
    'python-unsafe-deserialization':('medium','Potentially unsafe deserialization call.','Use a safe data format; never deserialize untrusted objects.'),
    'python-unsafe-yaml':('medium','Potentially unsafe YAML loader.','Prefer yaml.safe_load for untrusted YAML.'),
    'js-shell-execution':('medium','Child-process shell execution requires review.','Prefer argument arrays and avoid concatenating untrusted input.'),
    'workflow-untrusted-expression':('high','Potential untrusted GitHub event expression inside a shell command.','Pass event data through an environment variable and quote it safely.'),
    'workflow-write-all':('medium','Workflow requests write-all permissions.','Grant only the permissions required by each job.'),
    'workflow-unpinned-action':('low','External action is not pinned to a full commit SHA.','Pin reviewed third-party actions to immutable SHAs.'),
    'docker-remote-shell':('medium','Remote download piped into a shell.','Verify and pin downloaded artifacts before execution.'),
}
SOL=[('solidity-tx-origin',r'\btx\s*\.\s*origin\b'),('solidity-delegatecall',r'\.\s*delegatecall\s*\('),('solidity-selfdestruct',r'\bselfdestruct\s*\(')]
EVENT=r'\$\{\{\s*github\.event\.(?:pull_request\.(?:title|body|head\.ref)|issue\.(?:title|body)|comment\.body|head_commit\.message)[^}]*\}\}'
ACTION=r'^\s*-\s*uses:\s*["\x27]?([^@\s"\x27]+)@([^ #"\x27]+)'
def inspect(snap,identity_paths=None):
    identity_paths=identity_paths or {};findings=[]
    def add(path,line,rule,identity):
        severity,message,fix=RULES[rule]
        fp=hashlib.sha256(repr((identity_paths.get(path,path),rule,identity)).encode()).hexdigest()[:24]
        findings.append(dict(file=path,line=line,rule=rule,severity=severity,stage='security',message=message,fix=fix,fingerprint=fp))
    for path,text in snap.files.items():
        if path.endswith(('.py','.pyi')):
            try:tree=ast.parse(text)
            except (SyntaxError,ValueError,RecursionError):continue
            aliases={}
            for n in ast.walk(tree):
                if isinstance(n,ast.Import):
                    for a in n.names:aliases[a.asname or a.name.split('.')[0]]=a.name
                elif isinstance(n,ast.ImportFrom) and n.module:
                    for a in n.names:aliases[a.asname or a.name]=n.module+'.'+a.name
            for n in ast.walk(tree):
                if not isinstance(n,ast.Call):continue
                fn=n.func
                if isinstance(fn,ast.Name):name=aliases.get(fn.id,fn.id)
                elif isinstance(fn,ast.Attribute) and isinstance(fn.value,ast.Name):name=aliases.get(fn.value.id,fn.value.id)+'.'+fn.attr
                else:continue
                if name in ('pickle.load','pickle.loads','dill.load','dill.loads','marshal.load','marshal.loads'):
                    add(path,n.lineno,'python-unsafe-deserialization',name)
                if name in ('yaml.unsafe_load','yaml.unsafe_load_all') or name in ('yaml.load','yaml.load_all') and not any(k.arg=='Loader' and isinstance(k.value,ast.Attribute) and k.value.attr in ('SafeLoader','CSafeLoader') for k in n.keywords):
                    add(path,n.lineno,'python-unsafe-yaml',name)
        elif path.endswith('.sol'):
            # Remove comments and quoted literals while preserving line numbering.
            cleaned=re.sub(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',lambda m:''.join('\n' if c=='\n' else ' ' for c in m.group()),text)
            for rule,pat in SOL:
                for m in re.finditer(pat,cleaned):add(path,cleaned.count('\n',0,m.start())+1,rule,m.group())
        elif path.endswith(('.js','.jsx','.ts','.tsx','.mjs','.cjs')):
            if re.search(r'["\x27](?:node:)?child_process["\x27]',text):
                for m in re.finditer(r'\b(?:exec|execSync)\s*\(',text):
                    add(path,text.count('\n',0,m.start())+1,'js-shell-execution',m.group())
        elif path.startswith('.github/workflows/') and path.endswith(('.yml','.yaml')):
            for i,line in enumerate(text.splitlines(),1):
                if re.match(r'^\s*permissions:\s*write-all\b',line):add(path,i,'workflow-write-all','write-all')
                if m:=re.match(ACTION,line):
                    if not m[1].startswith(('./','docker://')) and not re.fullmatch(r'[a-fA-F0-9]{40}',m[2]):add(path,i,'workflow-unpinned-action',m[1]+'@'+m[2])
                # Only inline run or indented shell block lines, not env declarations.
                if re.match(r'^\s*(?:-\s*)?run:\s*[^|>]',line) and re.search(EVENT,line):
                    add(path,i,'workflow-untrusted-expression','inline-run')
            block=None
            for i,line in enumerate(text.splitlines(),1):
                indent=len(line)-len(line.lstrip())
                if block is not None and line.strip() and indent<=block:block=None
                if block is not None and re.search(EVENT,line):add(path,i,'workflow-untrusted-expression','block-run')
                if re.match(r'^\s*(?:-\s*)?run:\s*[|>][-+]?\s*$',line):block=indent
        elif PurePosixPath(path).name=='Dockerfile':
            for i,line in enumerate(text.splitlines(),1):
                if re.search(r'\b(?:curl|wget)\b[^|\n]*\|\s*(?:ba)?sh\b',line):add(path,i,'docker-remote-shell','download-pipe')
    return findings

def compare_security(base,head):
    from .repository import exact_renames
    old=inspect(base);new=inspect(head);renames=exact_renames(base,head)
    matched=inspect(base,renames) if renames else old
    counts=Counter(f['fingerprint'] for f in matched);introduced=[];existing=[]
    for f in new:
        k=f['fingerprint']
        if counts[k]:counts[k]-=1;existing.append(f)
        elif f['file'] in base.files or f['file'] not in base.inventory:introduced.append(f)
    resolved=[]
    for f,alias in zip(old,matched):
        k=alias['fingerprint']
        if counts[k] and (f['file'] in head.files or f['file'] not in head.inventory):counts[k]-=1;resolved.append(f)
    return {'introduced':introduced,'pre_existing':existing,'resolved':resolved,'scope':'Independent static review hints; no exploitability or vulnerability-database verification. Not inputs to the existing version-1 context model.'}
