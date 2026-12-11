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
    def edges(x):return {(e['source'],e['target'],e['kind']):e for e in x['edges']}
    def unknown(x):return {(d.get('file'),d.get('target')):d for d in x.get('unresolved_dependencies',x.get('unknown_dependencies',[]))}
    def cycles(x):return {tuple(sorted(c.get('nodes',[]))):c for c in x.get('circular_dependencies',[])}
    def integrations(x):return {n['label'] for n in x['nodes'] if n['layer']=='external' or str(n.get('evidence_kind','')).startswith(('imported','inferred integration'))}
    ar,br=routes(a),routes(b);an,bn=nodes(a),nodes(b);ae,be=edges(a),edges(b);au,bu=unknown(a),unknown(b)
    ac,bc=cycles(a),cycles(b);ai,bi=integrations(a),integrations(b)
    complete=bool(base['complete'] and head['complete'])
    added_component_ids=sorted(bn.keys()-an.keys());removed_component_ids=sorted(an.keys()-bn.keys())
    changed_components=[]
    for ident in sorted(an.keys()&bn.keys()):
        old,new=an[ident],bn[ident]
        old_files=set(old.get('files',[]));new_files=set(new.get('files',[]))
        old_symbols=set(old.get('symbols',[]));new_symbols=set(new.get('symbols',[]))
        changed=[key for key in ('label','layer','component_type','entrypoint','configuration') if old.get(key)!=new.get(key)]
        if changed or old_files!=new_files or old_symbols!=new_symbols:
            changed_components.append(dict(id=ident,label=new['label'],changed_fields=changed,
                added_files=sorted(new_files-old_files)[:30],removed_files=sorted(old_files-new_files)[:30] if complete else [],
                added_symbols=sorted(new_symbols-old_symbols)[:30],removed_symbols=sorted(old_symbols-new_symbols)[:30] if complete else []))
    def rel_detail(e, nmap):
        return {**e, 'source_label': nmap.get(e['source'], {}).get('label', e['source']), 'target_label': nmap.get(e['target'], {}).get('label', e['target'])}
    return {'coverage_complete':complete,
            'added_routes':[br[k] for k in sorted(br.keys()-ar.keys())][:80],
            'removed_routes':[ar[k] for k in sorted(ar.keys()-br.keys())][:80] if complete else [],
            'added_components':[bn[k]['label'] for k in added_component_ids],
            'removed_components':[an[k]['label'] for k in removed_component_ids] if complete else [],
            'added_component_details':[dict(id=bn[k]['id'],label=bn[k]['label'],component_type=bn[k].get('component_type'),layer=bn[k]['layer']) for k in added_component_ids][:100],
            'removed_component_details':[dict(id=an[k]['id'],label=an[k]['label'],component_type=an[k].get('component_type'),layer=an[k]['layer']) for k in removed_component_ids][:100] if complete else [],
            'changed_components':changed_components[:100],
            'added_relationships':len(be.keys()-ae.keys()),'removed_relationships':len(ae.keys()-be.keys()) if complete else None,
            'added_relationship_details':[rel_detail(be[k], bn) for k in sorted(be.keys()-ae.keys())][:100],
            'removed_relationship_details':[rel_detail(ae[k], an) for k in sorted(ae.keys()-be.keys())][:100] if complete else [],
            'added_integrations':sorted(bi-ai),
            'removed_integrations':sorted(ai-bi) if complete else [],
            'added_cycles':[bc[k] for k in sorted(bc.keys()-ac.keys())][:25],
            'resolved_cycles':[ac[k] for k in sorted(ac.keys()-bc.keys())][:25] if complete else [],
            'added_unknown_dependencies':[bu[k] for k in sorted(bu.keys()-au.keys())][:100],
            'resolved_unknown_dependencies':[au[k] for k in sorted(au.keys()-bu.keys())][:100] if complete else [],
            'scope':'Static bounded source inventory comparison from earliest base to latest head. Missing coverage cannot establish removals or resolutions; relationships are source observations or labeled inferences, not runtime changes.'}
