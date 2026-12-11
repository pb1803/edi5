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
    from src.preflight.architecture import architecture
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
        return {'repository':repo,'head_sha':pairs[-1][0]['sha'],'metadata_source':source,
            'requested':requested,'analyzed':len(pairs),'history_fetch_error':fail,
            'architecture':architecture(pairs[-1][2]),**result}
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
