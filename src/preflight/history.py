"""Bounded first-parent history and active issue ledger. Never executes repository code."""
from collections import defaultdict
from urllib.parse import quote
import json, os, time, re
import requests
from .github_snapshot import validate_repo, SHA, REF, request, ResponseTooLarge, SourceSnapshots
from .repository import snapshot, from_zip, MAX_ARCHIVE_BYTES, compare, inspect
from .security_review import inspect as security_inspect

MAX_COMMITS=10
DIFFERENTIAL={'removed-local-module','removed-imported-symbol','removed-declared-dependency'}

def metadata(session,repo,head,limit,deadline):
    if not REF.fullmatch(head) or '..' in head:raise ValueError('Invalid Git reference')
    # Read only public GitHub API. Optional host-only token is never used for archives.
    def get(path):
        return json.loads(request(session,'https://api.github.com/repos/'+repo+path,2_000_000,deadline))
    rows=get('/commits?per_page=40'+('' if head=='HEAD' else '&sha='+quote(head,safe='')))
    if not isinstance(rows,list) or not rows:raise ValueError('No GitHub commits found')
    by_sha={x.get('sha'):x for x in rows}
    current=rows[0];out=[]
    while current and len(out)<limit:
        sha=current.get('sha');parents=current.get('parents',[])
        base=parents[0].get('sha') if parents else None
        if not isinstance(sha,str) or not SHA.fullmatch(sha) or (base and not SHA.fullmatch(base)):raise ValueError('Invalid GitHub commit metadata')
        c=current.get('commit',{})
        out.append({'sha':sha,'base':base,'message':str(c.get('message','')).split('\n')[0][:300],
                    'date':str(c.get('author',{}).get('date',''))[:40]})
        if not base or len(out)==limit:break
        current=by_sha.get(base) or get('/commits/'+base)
    return out

def validate_chain(rows,limit):
    if not rows or len(rows)>limit:raise ValueError('Invalid pinned commit count')
    for i,row in enumerate(rows):
        if not SHA.fullmatch(row['sha']) or (row.get('base') and not SHA.fullmatch(row['base'])):raise ValueError('Full immutable SHAs required')
        if i+1<len(rows) and row.get('base')!=rows[i+1]['sha']:raise ValueError('Pinned pairs must form a first-parent chain')
    if len({x['sha'] for x in rows})!=len(rows):raise ValueError('Repeated commit')
    return rows

def fetch_history(repo,head='HEAD',limit=10,pinned=None,progress=None):
    progress=progress or (lambda _:None)
    progress('Resolving immutable commit metadata')
    repo=validate_repo(repo);deadline=time.monotonic()+65
    if pinned is None:
        with requests.Session() as session:
            session.trust_env=False;session.headers.update({'Accept':'application/vnd.github+json','User-Agent':'Preflight-public-history'})
            token=os.getenv('PREFLIGHT_GITHUB_TOKEN')
            if token:session.headers['Authorization']='Bearer '+token
            rows=metadata(session,repo,head,limit,deadline)
    else:
        rows=validate_chain(pinned,limit)
    source='GitHub API first-parent metadata' if pinned is None else 'Client-supplied pinned GitHub commit pairs; ancestry not independently verified'
    # Download newest first so a partial result always represents a contiguous latest suffix.
    # All snapshots in one comparison use the same inventory identity scheme.
    # If any archive is too large, restart the bounded chain using only source blobs.
    selective=False;reader=None
    while True:
        snaps={};fail=None;usable=[];retry=False
        with requests.Session() as session:
            session.trust_env=False;session.headers.update({'User-Agent':'Preflight-public-history'})
            def archive(sha):
                if sha is None:return snapshot([])
                if sha not in snaps:
                    snaps[sha]=reader.read(sha) if selective else from_zip(request(session,f'https://codeload.github.com/{repo}/zip/{sha}',MAX_ARCHIVE_BYTES,deadline))
                return snaps[sha]
            for i,row in enumerate(rows,1):
                progress(f'{"Fetching supported source files" if selective else "Downloading snapshot pair"} {i} of {len(rows)}')
                try:
                    b=archive(row['base']);h=archive(row['sha'])
                    usable.append((row,b,h))
                except ResponseTooLarge as exc:
                    if not selective:retry=True;break
                    fail=str(exc)[:250];break
                except (ValueError,requests.RequestException,TimeoutError) as exc:
                    fail=str(exc)[:250];break
        if not retry:break
        selective=True;reader=SourceSnapshots(repo,deadline)

    if not usable:raise ValueError(f'Unable to fetch latest commit pair: {fail}')
    return repo,list(reversed(usable)),source,fail,len(rows)

def finding_key(f):
    return (f['file'],f['rule'],f['fingerprint'])

def direct(snap):
    return {finding_key(f):f for f in inspect(snap)['findings']+security_inspect(snap)}

def analyze_history(pairs,report_fn,progress=None):
    """Each pair is chronological. Carry differential findings via a known-good reference.
    An incomplete snapshot never clears a previously observed issue.
    """
    active={};refs={};resolved=[];commits=[];baseline=pairs[0][1]
    for key,f in direct(baseline).items():
        active[key]={'finding':f,'introduced_sha':None,'status':'active'}
    for i,(row,b,h) in enumerate(pairs,1):
        if progress:progress(f'Analyzing commit {i} of {len(pairs)}')
        r=report_fn(b,h);complete=r['coverage']['complete_supported_scope']
        now=direct(h);new_f=r['introduced']+r['security_review']['introduced']
        # Carry exact-move direct findings without inventing a resolution/reintroduction.
        moves={x['from']:x['to'] for x in r.get('renames',[])}
        if moves and complete:
            before=inspect(b)['findings']+security_inspect(b)
            aliases=inspect(b,moves)['findings']+security_inspect(b,moves)
            for f,alias in zip(before,aliases):
                if f['file'] not in moves:continue
                old_key=finding_key(f)
                new_key=(moves[f['file']],alias['rule'],alias['fingerprint'])
                if old_key in active and new_key in now and new_key not in active:
                    active[new_key]={**active.pop(old_key),'finding':now[new_key]}
        # Cross-file regressions are comparative, so their original known-good
        # snapshot remains the evidence until the broken relationship is restored.
        for f in new_f:
            if f['rule'] in DIFFERENTIAL:refs.setdefault(finding_key(f),b)
        if complete:
            cache={}
            for key,reference in list(refs.items()):
                k=id(reference)
                if k not in cache:cache[k]={finding_key(f):f for f in compare(reference,h)['introduced'] if f['rule'] in DIFFERENTIAL}
                if key in cache[k]:now[key]=cache[k][key]
                else:refs.pop(key)
        else:
            for key in refs:
                if key in active:now[key]=active[key]['finding']
        for f in new_f:now[finding_key(f)]=f
        fresh=[];cleared=[]
        if complete:
            for key in list(active):
                if key not in now:
                    item={**active.pop(key),'resolved_sha':row['sha'],'status':'resolved'}
                    resolved.append(item);cleared.append(item)
        else:
            for item in active.values():item['status']='unverified'
        for key,f in now.items():
            if key not in active:
                active[key]={'finding':f,'introduced_sha':row['sha'],'status':'active' if complete else 'unverified'}
                fresh.append(active[key].copy())
            else:active[key]={**active[key],'finding':f,'status':'active' if complete else 'unverified'}
        commits.append({**row,'report':r,'new_issues':fresh,'resolved_issues':cleared,
            'active_count':len(active),'active_high':sum(x['finding']['severity']=='high' for x in active.values()),
            'state_verified':complete})
    return {'commits':commits,'active_issues':list(active.values()),'resolved_issues':resolved,
            'current_complete':bool(commits[-1]['state_verified']),
            'scope':'Current direct findings plus tracked comparative regressions within analyzed first-parent window. Earlier comparative issues may be unknown. Repeated identical fingerprints are grouped.'}
