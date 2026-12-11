import os
from pathlib import Path
from functools import lru_cache
import importlib
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from src.preflight.predictor import predict
from src.preflight.artifacts import paths_from_env, load_models
from src.preflight.static import analyze
from api.repository_routes import router as repository_router

ROOT = Path(__file__).resolve().parents[1]
app = FastAPI(title='Preflight v3',version='3.0.0')
app.include_router(repository_router)
if os.getenv('PREFLIGHT_PUBLIC_DEMO')=='1':
    from api.demo_guard import DemoGuard
    app.add_middleware(DemoGuard)

class SourceFile(BaseModel):
    path: str = Field(min_length=1,max_length=1024)
    content: str = Field(max_length=200_000)

class Prediction(BaseModel):
    diff: str = Field(max_length=300_000)
    files: list[SourceFile | str] = Field(default_factory=list,max_length=50)
    repo: str | None = Field(default=None,max_length=300)
    pr_number: int | None = Field(default=None,ge=1)

    @field_validator('files')
    @classmethod
    def total_size(cls, files):
        if sum(len(f.content) for f in files if isinstance(f,SourceFile)) > 500_000:
            raise ValueError('file content exceeds aggregate limit')
        return files

    def sources(self):
        return [f.model_dump() for f in self.files if isinstance(f,SourceFile)]

@app.get('/health')
def health():
    root,ckpt,calibration,_=paths_from_env()
    return {'status':'healthy','version':'3.0.0','checkpoint_present':Path(ckpt).is_file(),'tfidf_present':any((Path(root)/f).is_file() for f in ('tfidf.joblib','tfidf_portable.npz')),'calibration_present':Path(calibration).is_file()}

@app.get('/health/models')
def model_health():
    cb,tf,xgb,params=load_models(*paths_from_env())
    return {'loaded':{'codebert':cb is not None,'tfidf':tf is not None,'xgboost':xgb is not None},'calibration_methods':{k:v.get('method','platt') for k,v in params.items()},'run_id':getattr(cb,'run_id',None),'legacy':getattr(cb,'legacy',None)}

@app.post('/predict')
def prediction(payload: Prediction):
    if not payload.diff.strip() and not payload.sources():
        raise HTTPException(400,'Provide nonempty diff or complete source files.')
    result=predict(payload.diff,payload.sources())
    from src.preflight.review_decision import review_decision
    # A diff-only request cannot establish whole-repository completeness.
    result['review']=review_decision(result,result['errors'],False,int(bool(payload.diff.strip() or payload.sources())))
    result['review']['scope']='submitted diff and optional source files only'
    return result

@app.post('/static')
def static(payload: Prediction):
    if not payload.diff.strip() and not payload.sources(): raise HTTPException(400,'No input.')
    return {'errors':analyze(payload.diff,payload.sources())}

@lru_cache(maxsize=1)
def legacy():
    # Original module is preserved by the overlay installer and imported only on demand.
    try: return importlib.import_module('api.legacy_explorer')
    except (OSError,ImportError,ValueError): return None

@app.get('/api/stats')
def stats():
    m=legacy()
    if m: return m.stats()
    return {'available':False,'total_samples':0,'message':'Optional dataset explorer files are not installed.'}

@app.get('/api/repositories')
def repositories():
    m=legacy(); return m.repositories() if m else []

@app.get('/api/samples')
def samples(repo:str|None=None,label:int|None=None,search:str|None=None,split:str|None=None,sort:str='created_at',order:str='desc',page:int=1,page_size:int=20):
    if page<1 or not 1<=page_size<=200: raise HTTPException(422,'Invalid pagination.')
    m=legacy(); return m.samples(repo,label,search,split,sort,order,page,page_size) if m else {'total':0,'page':page,'page_size':page_size,'items':[]}

@app.get('/api/samples/by-id')
def sample(repo:str,pr_number:int):
    m=legacy()
    if not m: raise HTTPException(404,'Dataset unavailable.')
    return m.sample_detail(repo,pr_number)

@app.get('/api/features/schema')
def schema():
    m=legacy(); return m.feature_schema() if m else {'features':[],'available':False}

@app.get('/api/metrics')
def metrics():
    import json
    path=Path(paths_from_env()[0])/'metrics.json'
    try:
        return {**json.loads(path.read_text(encoding='utf-8')), 'metrics_source':'configured_run'}
    except (OSError, ValueError, TypeError):
        try:
            return {**json.loads((ROOT/'docs/baseline-metrics.json').read_text(encoding='utf-8')), 'metrics_source':'published_cpu_baseline'}
        except (OSError, ValueError, TypeError):
            return {'available':False,'models':{}}

@app.get('/api/research')
def research():
    import json
    try: report=json.loads((ROOT/'docs/calibration-validation.json').read_text(encoding='utf-8'))
    except (OSError,ValueError): report=None
    return {'calibration_validation':report}

@app.get('/health/demo')
def demo_health():
    # Fixed synthetic samples only; do not expose source or execute submitted code.
    bad=predict('+def f()', [{'path':'demo.py','content':'def f()\n    return 1'}])
    good=predict('+def f():\n+    return 1',[{'path':'demo.py','content':'def f():\n    return 1'}])
    return {'bad':{'model_mode':bad['model_mode'],'calibrated':bad['probability_calibrated'],'risk':bad['risk_level'],'findings':len(bad['errors'])},'fixed':{'model_mode':good['model_mode'],'calibrated':good['probability_calibrated'],'risk':good['risk_level'],'findings':len(good['errors'])}}

@app.get('/api/history')
def history(request: Request):
    # Opt-in local UI history is stored in the browser, not on a shared server.
    return {'items':[],'storage':'client-local'}

@app.get('/',include_in_schema=False)
def index():
    dist=ROOT/'frontend/dist/index.html'
    if dist.is_file(): return FileResponse(dist)
    old=ROOT/'frontend/legacy.html'
    if old.is_file() and (ROOT/'frontend/data.bundle.js').is_file(): return FileResponse(old)
    return {'message':'Build frontend with npm run build; API docs at /docs.'}

@app.get('/legacy',include_in_schema=False)
def old_index():
    p=ROOT/'frontend/legacy.html'
    if not p.is_file(): raise HTTPException(404,'Legacy UI unavailable.')
    return FileResponse(p)

@app.get('/data.bundle.js',include_in_schema=False)
def data_bundle():
    p=ROOT/'frontend/data.bundle.js'
    if not p.is_file(): raise HTTPException(404,'Bundle unavailable.')
    return FileResponse(p,media_type='application/javascript')

if (ROOT/'frontend/dist/assets').is_dir():
    app.mount('/assets',StaticFiles(directory=ROOT/'frontend/dist/assets'),name='assets')
