"""Source-grounded architecture from supported indexed files, not generated fiction."""
from collections import Counter, defaultdict
from pathlib import PurePosixPath
import ast,re,json
from .repository import inspect
from .architecture_system import system_architecture

FRAMEWORKS={'fastapi':'FastAPI','flask':'Flask','django':'Django','selenium':'Selenium',
'bs4':'BeautifulSoup','torch':'PyTorch','transformers':'Transformers','langchain':'LangChain',
'streamlit':'Streamlit','requests':'Requests','sqlalchemy':'SQLAlchemy','sqlmodel':'SQLModel',
'react':'React','next':'Next.js','express':'Express','vite':'Vite','xgboost':'XGBoost','sklearn':'scikit-learn'}
def architecture(snap):
    graph=inspect(snap);files=snap.files;groups=defaultdict(list);tech=defaultdict(set);entry=[];routes=[]
    for path,text in sorted(files.items()):
        parts=PurePosixPath(path).parts;group=parts[0] if len(parts)>1 else 'root'
        groups[group].append(path)
        if path.endswith('.py'):
            try:
                tree=ast.parse(text)
                for n in ast.walk(tree):
                    names=[a.name for a in n.names] if isinstance(n,ast.Import) else [n.module] if isinstance(n,ast.ImportFrom) and n.module else []
                    for name in names:
                        top=name.split('.')[0]
                        if top in FRAMEWORKS:tech[FRAMEWORKS[top]].add(path)
                    if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
                        for d in n.decorator_list:
                            if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr in ('get','post','put','delete','patch') and d.args and isinstance(d.args[0],ast.Constant) and isinstance(d.args[0].value,str):
                                routes.append({'file':path,'line':n.lineno,'method':d.func.attr.upper(),'path':d.args[0].value[:180]})
                if PurePosixPath(path).name in ('main.py','app.py','manage.py','wsgi.py','asgi.py'):entry.append(path)
            except (SyntaxError,ValueError,RecursionError):pass
        if path.endswith('package.json'):
            try:
                data=json.loads(text)
                for key in ('dependencies','devDependencies'):
                    for dep in data.get(key,{}):
                        if dep in FRAMEWORKS:tech[FRAMEWORKS[dep]].add(path)
            except (ValueError,TypeError,AttributeError):pass
        if PurePosixPath(path).name in ('main.tsx','main.jsx','index.ts','index.js','server.js','App.tsx'):entry.append(path)
    edges=sorted(graph['edges']);group_edges=Counter()
    def group(p):return p.split('/')[0] if '/' in p else 'root'
    for a,b in edges:
        if group(a)!=group(b):group_edges[group(a),group(b)]+=1
    nodes=[{'name':g,'file_count':len(ps),'files':ps[:40]} for g,ps in sorted(groups.items())]
    technologies=[{'name':n,'evidence':sorted(ps)[:20]} for n,ps in sorted(tech.items())]
    desc=f'This snapshot contains {len(files)} indexed supported files across {len(groups)} top-level groups, with {len(edges)} detected local dependency relationships.'
    if technologies:desc+=' The source or manifests reference '+', '.join(x['name'] for x in technologies)+'.'
    if routes:desc+=f' We found {len(routes)} route-like Python decorators with literal paths.'
    if entry:desc+=' Candidate entry points include '+', '.join(entry[:5])+'.'
    return {'description':desc,'nodes':nodes,'edges':[{'dependency':a,'consumer':b} for a,b in edges[:600]],
        'group_edges':[{'dependency':a,'consumer':b,'count':n} for (a,b),n in sorted(group_edges.items())],
        'technologies':technologies,'entrypoints':entry[:40],'routes':routes[:80],
        'complete':snap.complete,'indexed':len(files),'eligible':snap.eligible,'skipped':snap.skipped,
        'scope':'Observed imports, manifests and route-like decorators, not a runtime call graph. Unsupported files and dynamic dependencies are not represented.',
        'system':system_architecture(snap,graph)}


def architecture_delta(base,head):
    """Compare bounded source-evidenced route and component inventory across a window."""
    a=base['system'];b=head['system']
    def routes(x):return {(r['method'],r['path'],r['file']):r for r in x['routes']}
    def nodes(x):return {n['id']:n for n in x['nodes']}
    def edges(x):return {(e['source'],e['target'],e['kind']) for e in x['edges']}
    ar,br=routes(a),routes(b);an,bn=nodes(a),nodes(b);ae,be=edges(a),edges(b)
    complete=bool(base['complete'] and head['complete'])
    return {'coverage_complete':complete,
            'added_routes':[br[k] for k in sorted(br.keys()-ar.keys())][:80],
            'removed_routes':[ar[k] for k in sorted(ar.keys()-br.keys())][:80] if complete else [],
            'added_components':[bn[k]['label'] for k in sorted(bn.keys()-an.keys())],
            'removed_components':[an[k]['label'] for k in sorted(an.keys()-bn.keys())] if complete else [],
            'added_relationships':len(be-ae),'removed_relationships':len(ae-be) if complete else None,
            'scope':'Static bounded inventory comparison from earliest base to latest head. Missing coverage cannot establish removals; group changes are not runtime changes.'}
