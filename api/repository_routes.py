"""Repository endpoints: public GitHub scans or explicitly supplied snapshots."""
from collections import deque
from threading import BoundedSemaphore, Lock
import time
import zipfile
import requests
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator
from src.preflight.repository import snapshot, compare, diff_for
from src.preflight.github_snapshot import fetch_pair

router=APIRouter(prefix='/api/repository',tags=['Repository intelligence'])
slots=BoundedSemaphore(1); lock=Lock(); recent=deque()

class GitHubScan(BaseModel):
    repository:str=Field(min_length=3,max_length=220)
    head:str=Field(default='HEAD',min_length=1,max_length=100)
    base:str|None=Field(default=None,max_length=100)

class File(BaseModel):
    path:str=Field(min_length=1,max_length=1024)
    content:str=Field(max_length=100_000)

class Pair(BaseModel):
    base:list[File]=Field(max_length=300)
    head:list[File]=Field(max_length=300)
    base_omitted:int=Field(default=0,ge=0,le=100_000)
    head_omitted:int=Field(default=0,ge=0,le=100_000)
    @model_validator(mode='after')
    def limit(self):
        if sum(len(f.content.encode('utf-8')) for f in self.base+self.head)>600_000:raise ValueError('snapshot payload exceeds 600KB content limit')
        return self


def report(a,b):
    from src.preflight.security_review import compare_security
    d=compare(a,b);d['security_review']=compare_security(a,b);diff=diff_for(a,b);d['prediction']=None;d['tree_comparison']=None
    if diff:
        # The existing trained model is a diff-only model, not yet repository-context trained.
        from src.preflight.predictor import predict
        p=predict(diff,[])
        d['prediction']={k:p.get(k) for k in ('failure_probability','probability_calibrated','model_mode','calibration_method','alert_threshold','breakdown')}
        d['prediction']['scope']='reconstructed supported-file diff; not a repository-context model'
        from src.preflight.model_provenance import current_provenance
        d['prediction']['provenance']=current_provenance(p.get('model_mode','unknown'))
        from pathlib import Path
        from src.preflight.benchmark_models import scores
        try:d['tree_comparison']=scores(diff,Path(__file__).resolve().parents[1]/'docs')
        except (OSError,ValueError,ImportError):pass
    else:d['prediction_reason']='No changed supported text or scan coverage incomplete/diff exceeds model limit.'
    from src.preflight.review_decision import review_decision
    findings=d['introduced']+d['security_review']['introduced']
    d['review']=review_decision(d['prediction'],findings,d['coverage']['complete_supported_scope'],d['changed_count'])
    models=(d['tree_comparison'] or {}).get('models',{})
    if len(models)==2 and all('monotonic' in m for m in models.values()):
        alerts={name:m['monotonic']['alert'] for name,m in models.items()}
        agreement=len(set(alerts.values()))==1
        d['model_decision']={'alerts':alerts,'agreement':agreement,'policy':'Evaluate both; disagreement or any tree alert prompts review. No per-commit winner is known without an actual outcome.','selection':'dual-model advisory'}
        if any(alerts.values()) and d['review']['status']=='NO_BLOCKING_EVIDENCE':
            d['review']['status']='REVIEW';d['review']['reasons'].append('Structural model alert; inspect the change.')
    else:d['model_decision']=None
    return d

@router.post('/scan')
def scan_remote(payload:GitHubScan):
    with lock:
        now=time.monotonic()
        while recent and recent[0]<now-60:recent.popleft()
        if len(recent)>=6:raise HTTPException(429,'Public GitHub scan quota reached; retry later.')
        recent.append(now)
    if not slots.acquire(blocking=False):raise HTTPException(429,'Another repository scan is running.')
    try:
        repo,base,head,a,b=fetch_pair(payload.repository,payload.head,payload.base)
        return {'repository':repo,'base_sha':base,'head_sha':head,**report(a,b)}
    except (ValueError,zipfile.BadZipFile) as exc:raise HTTPException(400,str(exc)) from exc
    except (requests.RequestException,TimeoutError) as exc:raise HTTPException(502,'GitHub fetch failed or timed out.') from exc
    finally:slots.release()

@router.post('/snapshots')
def scan_snapshots(payload:Pair):
    if not slots.acquire(blocking=False):raise HTTPException(429,'Another repository scan is running.')
    try:
        def load(files,omitted):
            return snapshot(((f.path,f.content) for f in files),skipped={'client_omitted':omitted} if omitted else None,eligible_count=len(files)+omitted)
        return report(load(payload.base,payload.base_omitted),load(payload.head,payload.head_omitted))
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc
    finally:slots.release()

@router.get('/benchmark')
def benchmark():
    import json
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'docs/tree-benchmark.json'
    try:return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError):raise HTTPException(503,'Measured tree benchmark not available.')


@router.get('/evidence')
def research_evidence():
    """Aggregate only committed measured research reports, never raw source."""
    import json
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]/'docs'
    try:
        return {'repository_holdout':json.loads((root/'repository-holdout.json').read_text(encoding='utf-8')),
                'context_pilot':json.loads((root/'research/context-pilot-summary.json').read_text(encoding='utf-8'))}
    except (OSError,ValueError):raise HTTPException(503,'Research evidence not available.')


@router.get('/calibration-followup')
def calibration_followup():
    """Separate exploratory report; does not alter deployed score calibration."""
    import json
    from pathlib import Path
    try:return json.loads((Path(__file__).resolve().parents[1]/'docs/research/monotonic-calibration.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):raise HTTPException(503,'Calibration follow-up not available.')


@router.get('/gpu-evaluation')
def gpu_evaluation():
    """Offline GPU results are distinct from the currently loaded serving model."""
    import json
    from pathlib import Path
    try:return json.loads((Path(__file__).resolve().parents[1]/'docs/research/codebert-v3-gpu.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):raise HTTPException(503,'GPU evaluation not available.')


@router.get('/context-evaluation')
def context_evaluation():
    """Learned context models are measured research, not enabled for serving."""
    import json
    from pathlib import Path
    try:return json.loads((Path(__file__).resolve().parents[1]/'docs/research/context-grouped.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):raise HTTPException(503,'Context evaluation unavailable.')

@router.get('/external-evaluation')
def external_evaluation():
    """Frozen CPU external outcomes and pinned examples, not hybrid evaluation."""
    import json
    from pathlib import Path
    try:return json.loads((Path(__file__).resolve().parents[1]/'docs/research/external-commit-evaluation.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):raise HTTPException(503,'External evaluation unavailable.')

@router.get('/model-selection')
def model_selection():
    import json
    from pathlib import Path
    try:return json.loads((Path(__file__).resolve().parents[1]/'docs/research/model-selection.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):raise HTTPException(503,'Model selection metadata unavailable.')


class PinnedCommit(BaseModel):
    sha:str=Field(pattern=r'^[a-fA-F0-9]{40}$')
    base:str|None=Field(default=None,pattern=r'^[a-fA-F0-9]{40}$')
    message:str=Field(default='',max_length=300)
    date:str=Field(default='',max_length=40)

class HistoryRequest(BaseModel):
    repository:str=Field(min_length=3,max_length=220)
    head:str=Field(default='HEAD',min_length=1,max_length=100)
    limit:int=Field(default=5,ge=1,le=10)
    pinned:list[PinnedCommit]|None=Field(default=None,max_length=10)

def history_result(payload:HistoryRequest,progress=None):
    from src.preflight.history import fetch_history,analyze_history
    from src.preflight.architecture import architecture,architecture_delta
    with lock:
        now=time.monotonic()
        while recent and recent[0]<now-60:recent.popleft()
        if len(recent)>=6:raise HTTPException(429,'Public GitHub scan quota reached; retry later.')
        recent.append(now)
    if not slots.acquire(blocking=False):raise HTTPException(429,'Another repository scan is running.')
    try:
        repo,pairs,source,fail,requested=fetch_history(payload.repository,payload.head,payload.limit,
            [p.model_dump() for p in payload.pinned] if payload.pinned is not None else None,progress=progress)
        result=analyze_history(pairs,report,progress=progress)
        if progress:progress('Building architecture and final report')
        latest=architecture(pairs[-1][2]);earliest=architecture(pairs[0][1])
        architecture_changes=architecture_delta(earliest,latest)
        latest['system']['architecture_changes']=architecture_changes
        return {'repository':repo,'head_sha':pairs[-1][0]['sha'],'metadata_source':source,
            'requested':requested,'analyzed':len(pairs),'history_fetch_error':fail,
            'architecture':latest,'architecture_changes':architecture_changes,**result}
    except (ValueError,zipfile.BadZipFile) as exc:raise HTTPException(400,str(exc)) from exc
    except (requests.RequestException,TimeoutError) as exc:raise HTTPException(502,'GitHub history fetch failed or timed out.') from exc
    finally:slots.release()


@router.post('/history')
def history_remote(payload:HistoryRequest):
    return history_result(payload)

@router.post('/jobs',status_code=202)
def submit_job(payload:HistoryRequest):
    import os,re
    from api.scan_jobs import scan_jobs,Busy
    from src.preflight.github_snapshot import validate_repo
    try:repo=validate_repo(payload.repository)
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc
    # Cache only verified GitHub metadata for an immutable full SHA. Mutable refs and
    # client-supplied pairs are always refreshed. Scope this to the deployed code version.
    release=os.getenv('RENDER_GIT_COMMIT')
    key=f'{release}:rename-v2:{repo.lower()}:{payload.head.lower()}:{payload.limit}' if release and payload.pinned is None and re.fullmatch(r'[a-fA-F0-9]{40}',payload.head) else None
    try:
        job=scan_jobs().submit(repo,lambda progress:history_result(payload,progress),key)
        return {'id':job,'status_url':'/api/repository/jobs/'+job}
    except Busy as exc:raise HTTPException(429,str(exc)) from exc

@router.get('/jobs/{job_id}')
def get_job(job_id:str):
    from api.scan_jobs import scan_jobs
    result=scan_jobs().get(job_id)
    if result is None:raise HTTPException(404,'Scan expired or unavailable; start a new scan.')
    return result


class ReviewRequest(BaseModel):
    sha:str=Field(pattern=r'^[a-fA-F0-9]{40}$')
    intent:str=Field(pattern=r'^(decision|fixes|tests|models)$')

class DiffRequest(BaseModel):
    sha:str=Field(pattern=r'^[a-fA-F0-9]{40}$')
    path:str=Field(min_length=1,max_length=1024)

def selected_commit(job_id,sha):
    from api.scan_jobs import scan_jobs
    job=scan_jobs().get(job_id)
    if not job or job['status']!='completed':raise HTTPException(404,'Completed scan unavailable or expired')
    result=job['result'];commit=next((c for c in result['commits'] if c['sha']==sha),None)
    if commit is None:raise HTTPException(404,'Commit not present in this scan')
    return result,commit

@router.post('/jobs/{job_id}/assistant')
def assistant_review(job_id:str,payload:ReviewRequest):
    from src.preflight.developer_review import explain_commit
    result,commit=selected_commit(job_id,payload.sha)
    return explain_commit(result['repository'],commit,payload.intent)

@router.get('/jobs/{job_id}/outcome/{sha}')
def ci_outcome(job_id:str,sha:str):
    from src.preflight.ci_outcomes import public_outcome
    from api.scan_jobs import scan_jobs
    result,commit=selected_commit(job_id,sha)
    jobs=scan_jobs()
    cached=jobs.ci_observation(result['repository'],commit['sha'])
    if cached is not None:return cached
    if not slots.acquire(blocking=False):raise HTTPException(429,'Another public analysis is running.')
    try:return jobs.record_ci_observation(public_outcome(result['repository'],commit['sha']))
    except (ValueError,requests.RequestException,TimeoutError) as exc:raise HTTPException(502,'Public exact-head CI evidence unavailable; retry or inspect GitHub checks.') from exc
    finally:slots.release()

@router.post('/jobs/{job_id}/diff')
def commit_diff(job_id:str,payload:DiffRequest):
    from src.preflight.developer_review import diff_rows
    from src.preflight.github_snapshot import request,MAX_ARCHIVE_BYTES
    from src.preflight.repository import from_zip,safe_path,SECRET
    result,commit=selected_commit(job_id,payload.sha)
    if not safe_path(payload.path) or payload.path not in commit['report']['changed_files']:raise HTTPException(400,'Choose a supported changed file from this report')
    old_path=next((x['from'] for x in commit['report'].get('renames',[]) if x['to']==payload.path),payload.path)
    if not slots.acquire(blocking=False):raise HTTPException(429,'Another public analysis is running.')
    try:
        deadline=time.monotonic()+25;repo=result['repository']
        with requests.Session() as session:
            session.trust_env=False;session.headers.update({'User-Agent':'Preflight-public-diff'})
            def archive(sha):
                return from_zip(request(session,f'https://codeload.github.com/{repo}/zip/{sha}',MAX_ARCHIVE_BYTES,deadline))
            base=archive(commit['base']) if commit['base'] else snapshot([])
            head=archive(commit['sha'])
        if old_path in base.inventory and old_path not in base.files or payload.path in head.inventory and payload.path not in head.files:
            raise ValueError('File not completely indexed')
        old=base.files.get(old_path);new=head.files.get(payload.path)
        # Do not display a file containing a likely secret (including multi-line keys).
        if any(SECRET.search(t) for t in (old,new) if t is not None):raise ValueError('Possible credential present; interactive diff withheld')
        return {**diff_rows(old,new),'base_path':old_path,'head_path':payload.path}
    except (ValueError,requests.RequestException,TimeoutError,zipfile.BadZipFile) as exc:raise HTTPException(422,'Interactive diff unavailable for this file or size; inspect GitHub commit.') from exc
    finally:slots.release()


@router.get('/domain-evaluation')
def domain_evaluation():
    import json
    from pathlib import Path
    try:return json.loads((Path(__file__).resolve().parents[1]/'docs/research/domain-external-evaluation.json').read_text())
    except (OSError,ValueError):raise HTTPException(503,'Domain evaluation unavailable.')


@router.get('/domain-candidate-evaluation')
def domain_candidate_evaluation():
    """Measured research-only candidates; never load these into production inference."""
    import json
    from pathlib import Path
    try:return json.loads((Path(__file__).resolve().parents[1]/'docs/research/domain-candidate-evaluation.json').read_text())
    except (OSError,ValueError):raise HTTPException(503,'Domain candidate evaluation unavailable.')
