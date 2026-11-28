import ast
import re
import sys
import yaml
from .diffs import added_lines

RULES = {
    'bare-except': (r'\bexcept\s*:', 'medium', 'Bare except can conceal failures.', 'Catch the specific expected exception.'),
    'shell-execution': (r'\bos\.system\s*\(|\bshell\s*=\s*True\b', 'medium', 'Shell execution is risky with untrusted input.', 'Use subprocess with an argument list and shell=False.'),
    'secret': (r'(?i)(?:api[_-]?key|password|token|secret)\s*[:=]\s*[\"\'][^\"\']{8,}[\"\']|gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----', 'high', 'Possible hardcoded credential.', 'Remove the credential, rotate if real, and use a secret manager.'),
    'merge-conflict': (r'^\s*(?:<<<<<<< |=======\s*$|>>>>>>> )', 'high', 'Unresolved merge conflict.', 'Resolve the conflict and rerun checks.'),
}


def analyze(diff, files=()):
    out, seen = [], set()
    def add(file, line, rule, severity, message, fix):
        key = (file, line, rule)
        if key not in seen:
            seen.add(key)
            out.append(dict(file=file, line=line, rule=rule, category=rule, severity=severity, message=message, fix=fix))
    def scan(path, line, s):
        for rule, (pattern, severity, message, fix) in RULES.items():
            if re.search(pattern, s):
                add(path, line, rule, severity, message, fix)
    for path, line, s in added_lines(diff):
        scan(path, line, s)
        if path.endswith('.py') and re.match(r'\s*(?:from\s+\S+\s+import\s*$|import\s*$)', s):
            add(path, line, 'incomplete-import', 'high', 'Incomplete Python import.', 'Complete the import statement.')
        if path.startswith('.github/workflows/') and re.search(r'\buses:\s*[^@\s]+/[^@\s]+\s*$', s):
            add(path, line, 'action-ref', 'high', 'Remote GitHub Action has no version reference.', 'Pin the action to a verified commit SHA.')
    # Complete file content is required for syntax checking; never compile partial hunks.
    for f in files:
        if not isinstance(f, dict) or not isinstance(f.get('content'), str):
            continue
        path, content = f['path'], f['content']
        for i, s in enumerate(content.splitlines(), 1):
            scan(path, i, s)
        if path.endswith('.py'):
            try:
                tree = ast.parse(content, filename=path)
                compile(tree, path, 'exec')  # compile only, never execute
            except (SyntaxError, ValueError, RecursionError) as exc:
                add(path, getattr(exc, 'lineno', None), 'python-syntax', 'high', 'Python cannot compile this file.', 'Correct the syntax at the indicated line.')
            else:
                # Conservative module-level undefined-name hint; dynamic names may exist.
                import builtins
                defined = set(dir(builtins)) | {'__name__', '__file__', '__package__', '__doc__'}
                for n in ast.walk(tree):
                    if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store): defined.add(n.id)
                    elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)): defined.add(n.name)
                    elif isinstance(n, ast.arg): defined.add(n.arg)
                    elif isinstance(n, ast.alias): defined.add(n.asname or n.name.split('.')[0])
                if not any(isinstance(n, ast.alias) and n.name == '*' for n in ast.walk(tree)):
                    for n in ast.walk(tree):
                        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in defined:
                            add(path, n.lineno, 'possibly-undefined-name', 'low', f'Name {n.id} may be undefined.', 'Verify the name is defined or imported in this scope.')
        if path.endswith(('.yml', '.yaml')) and path.startswith('.github/workflows/'):
            try:
                doc = yaml.safe_load(content)
                if not isinstance(doc, dict) or not isinstance(doc.get('jobs'), dict) or not doc['jobs']:
                    add(path, None, 'workflow-jobs', 'high', 'Workflow requires a nonempty jobs mapping.', 'Declare at least one valid job.')
                else:
                    jobs = doc['jobs']
                    for job, config in jobs.items():
                        if not isinstance(config, dict):
                            add(path, None, 'workflow-job', 'high', f'Job {job} is not a mapping.', 'Correct job configuration.'); continue
                        needs = config.get('needs', [])
                        needs = [needs] if isinstance(needs, str) else needs
                        if not isinstance(needs, list) or any(not isinstance(n,str) or n not in jobs or n == job for n in needs):
                            add(path, None, 'workflow-needs', 'high', f'Job {job} has invalid dependencies.', 'Reference existing, different job IDs.')
            except (yaml.YAMLError, RecursionError):
                add(path, None, 'workflow-yaml', 'high', 'Workflow YAML is invalid.', 'Correct YAML indentation and structure.')
    # A conservative dependency hint only if a complete root requirements manifest is supplied.
    manifest = next((f['content'] for f in files if isinstance(f,dict) and f.get('path')=='requirements.txt' and isinstance(f.get('content'),str)), None)
    if manifest is not None and not any(line.lstrip().startswith(('-r','-e','--requirement','--editable')) for line in manifest.splitlines()):
        declared=set()
        for line in manifest.splitlines():
            m=re.match(r'\s*([A-Za-z0-9_.-]+)',line)
            if m: declared.add(m.group(1).lower().replace('-','_'))
        aliases={'yaml':'pyyaml','PIL':'pillow','cv2':'opencv_python','dotenv':'python_dotenv','sklearn':'scikit_learn','bs4':'beautifulsoup4'}
        local={f['path'].split('/')[0].removesuffix('.py') for f in files if isinstance(f,dict) and 'path' in f}
        for f in files:
            if not isinstance(f,dict) or not f.get('path','').endswith('.py'): continue
            try: tree=ast.parse(f.get('content',''))
            except (SyntaxError,ValueError,RecursionError): continue
            for node in ast.walk(tree):
                imports=([a.name for a in node.names] if isinstance(node,ast.Import) else [node.module] if isinstance(node,ast.ImportFrom) and node.level==0 and node.module else [])
                for name in imports:
                    top=name.split('.')[0]; package=aliases.get(top,top).lower().replace('-','_')
                    if top not in sys.stdlib_module_names and top not in local and package not in declared:
                        add(f['path'],node.lineno,'possibly-missing-dependency','low',f'Import {top} is not declared in the supplied requirements.txt; it may be local or declared elsewhere.','Verify the import and declare its distribution if required.')
    return out[:100]


def static_score(findings):
    # Risk heuristic, NOT a calibrated probability.
    return min(.99, .04 + sum({'high': .66, 'medium': .20, 'low': .05}[f['severity']] for f in findings))
