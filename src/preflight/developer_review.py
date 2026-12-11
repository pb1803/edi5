"""Deterministic, evidence-grounded developer assistance; no external LLM or execution."""
from urllib.parse import quote
from difflib import SequenceMatcher

def evidence_link(repo,sha,path,line=None):
    return 'https://github.com/'+repo+'/blob/'+sha+'/'+quote(path,safe='/')+(f'#L{line}' if isinstance(line,int) and line>0 else '')

def explain_commit(repo,commit,intent):
    r=commit['report'];sha=commit['sha'];findings=r['introduced']+r['security_review']['introduced']
    high=[f for f in findings if f['severity']=='high'];p=r.get('prediction') or {};models=(r.get('tree_comparison') or {}).get('models',{})
    def finding(f):return {'file':f['file'],'line':f.get('line'),'rule':f['rule'],'severity':f['severity'],'reason':f['message'],'suggestion':f['fix'],'url':evidence_link(repo,sha,f['file'],f.get('line'))}
    evidence=[];steps=[]
    if intent=='decision':
        title='Why this review decision?'
        steps=list(r['review']['reasons']) or ['No new blocking evidence in the analyzed supported scope.']
        if high:evidence=[finding(f) for f in high[:10]]
        if not r['coverage']['complete_supported_scope']:steps.append('Coverage is incomplete; do not infer that omitted files are safe.')
    elif intent=='fixes':
        title='Prioritized corrections'
        evidence=[finding(f) for f in sorted(findings,key=lambda f:{'high':0,'medium':1,'low':2}.get(f['severity'],3))[:15]]
        steps=['Review the exact source evidence and apply fixes deliberately. Re-stage and re-run Preflight.'] if evidence else ['No new concrete findings in the analyzed scope. Run ordinary CI tests.']
    elif intent=='tests':
        title='Relevant tests and affected paths'
        for item in r['impact_paths'][:40]:
            if item.get('test'):
                evidence.append({'file':item['file'],'line':None,'rule':'potential-test-impact','severity':'review','reason':' → '.join(item['via']),'suggestion':'Run the relevant project test using its normal test runner.','url':evidence_link(repo,sha,item['file'])})
        steps=['Start with impacted test files and the changed modules. Run normal build, lint and integration jobs.'] if evidence else ['No specific affected tests were resolved from the supported dependency graph. Use the project CI configuration and run its normal test suite.']
    else:
        title='Model disagreement and calibration'
        for name,model in models.items():
            q=model.get('monotonic')
            if q:steps.append(f"{name}: {q['calibrated']:.2%} vs threshold {q['threshold']:.2%}; "+('alert' if q['alert'] else 'below threshold'))
        if p.get('probability_calibrated'):steps.append(f"Primary {p['model_mode']}: {p['failure_probability']:.2%} calibrated estimate.")
        if not steps:steps=['No calibrated estimate for this commit; coverage or supported changes may be missing.']
        steps.append('Models use different learned functions and thresholds. Scores cannot identify a winning model or a causal root cause for this individual commit.')
    return {'title':title,'steps':steps,'evidence':evidence,'mode':'Evidence-based rules and measured model outputs; not a generative LLM','scope':'Review suggestions, not execution, verified root cause, or a CI success guarantee.'}

def diff_rows(old,new,limit=400):
    """Bounded line-oriented diff. No unchanged source beyond nearby context."""
    if old is None and new is None:raise ValueError('Selected file is outside supported coverage')
    a=(old or '').splitlines();b=(new or '').splitlines()
    if max(len(a),len(b))>1500:raise ValueError('File exceeds the 1500-line interactive diff limit; use GitHub diff')
    result=[];truncated=False
    for group in SequenceMatcher(None,a,b,autojunk=True).get_grouped_opcodes(3):
        if result:result.append({'kind':'gap'})
        for tag,i,j,k,l in group:
            for z in range(max(j-i,l-k)):
                if len(result)>=limit:truncated=True;break
                result.append({'kind':tag,'old_line':i+z+1 if i+z<j else None,'old':a[i+z][:1000] if i+z<j else None,
                               'new_line':k+z+1 if k+z<l else None,'new':b[k+z][:1000] if k+z<l else None})
            if truncated:break
        if truncated:break
    return {'rows':result,'truncated':truncated,'scope':'Bounded line diff from public immutable snapshots; 400 rows, 1000 characters per line.'}
