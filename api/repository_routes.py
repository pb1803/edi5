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
