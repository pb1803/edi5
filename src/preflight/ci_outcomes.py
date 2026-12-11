"""Exact-head CI labels; never use Preflight review as ground truth."""
import json,re,time
import requests
from .github_snapshot import validate_repo,SHA,request
CI=re.compile(r'\b(test|tests|build|lint|typecheck|type.check|compile|integration|unit|pytest|ci|format|mypy|ruff|coverage|verify|check)\b',re.I)
ADMIN=re.compile(r'\b(label|labels|cla|license agreement|stale|triage|review|dependabot|metadata|codeowners|preflight)\b',re.I)

def label_checks(checks,sha):
    selected={}
    for c in checks:
        if c.get('head_sha')!=sha:continue
        name=c.get('name','');app=(c.get('app') or {}).get('slug','')
        if not CI.search(name) or ADMIN.search(name):continue
        key=(app,name);old=selected.get(key)
        if old is None or int(c.get('id',0))>int(old.get('id',0)):selected[key]=c
    if not selected:return None,[]
    if any(c.get('status')!='completed' for c in selected.values()):return None,[]
    relevant=[c for c in selected.values() if c.get('conclusion') not in ('skipped','neutral')]
    if not relevant or any(c.get('conclusion') not in ('success','failure','timed_out') for c in relevant):return None,[]
    return int(any(c['conclusion']!='success' for c in relevant)),[{'name':c['name'],'conclusion':c['conclusion'],'id':c['id']} for c in relevant]


def label_workflow_runs(runs,sha):
    """Fallback only when no substantive exact-head check runs exist."""
    checks=[]
    for r in runs:
        if r.get('event') not in ('pull_request','push') or r.get('head_sha')!=sha:continue
        checks.append({'id':r['id'],'head_sha':r['head_sha'],'name':r.get('name',''),'status':r.get('status'),'conclusion':r.get('conclusion'),'app':{'slug':'github-actions-workflow'}})
    return label_checks(checks,sha)


def public_outcome(repo,sha):
    repo=validate_repo(repo)
    if not SHA.fullmatch(sha):raise ValueError('Full commit SHA required')
    deadline=time.monotonic()+25
    with requests.Session() as session:
        session.trust_env=False
        session.headers.update({'Accept':'application/vnd.github+json','User-Agent':'Preflight-public-CI-outcomes'})
        def pages(path,field):
            rows=[]
            for page in range(1,4):
                separator='&' if '?' in path else '?'
                data=json.loads(request(session,'https://api.github.com/repos/'+repo+path+separator+f'per_page=100&page={page}',2_000_000,deadline))
                batch=data[field];rows.extend(batch)
                if len(batch)<100:return rows
            raise ValueError('CI check pagination exceeds supported limit')
        checks=pages(f'/commits/{sha}/check-runs?filter=latest','check_runs')
        label,selected=label_checks(checks,sha);source='check-runs'
        relevant=any(c.get('head_sha')==sha and CI.search(c.get('name','')) and not ADMIN.search(c.get('name','')) for c in checks)
        if label is None and not relevant:
            runs=pages(f'/actions/runs?head_sha={sha}','workflow_runs')
            label,selected=label_workflow_runs(runs,sha);source='workflow-runs'
        return {'repository':repo,'head_sha':sha,'status':'unknown' if label is None else 'failure' if label else 'success','label':label,'source':source,'checks':selected[:100],
                'scope':'Substantive completed exact-head checks only. Pending, ambiguous and administrative outcomes are not labeled. Failure is not proof of a code-caused error.'}
