"""Start the full, verified V3 hybrid service with a trusted private model directory.
Refuse to silently fall back to a baseline when the operator requested hybrid mode.
"""
import argparse, json, os
from pathlib import Path

def verify_artifacts(directory):
    from src.preflight.artifacts import sha256_file
    directory=Path(directory).resolve()
    status=json.loads((directory/'run_status.json').read_text())
    cal=json.loads((directory/'calibration.json').read_text())
    meta=cal.get('_meta',{})
    if status.get('status')!='complete' or not status.get('run_id') or status['run_id']!=meta.get('run_id'):
        raise ValueError('Expected a completed matching V3 run')
    if meta.get('hybrid')!='mean_codebert_tfidf':raise ValueError('Unexpected hybrid formula')
    for mode,file in {'tfidf':'tfidf.joblib','xgboost':'xgboost.joblib','codebert':'codebert_v3.pt'}.items():
        p=directory/file
        if sha256_file(p)!=meta.get('sha256',{}).get(mode):raise ValueError('Model hash mismatch: '+mode)
    return directory,status['run_id']

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--artifacts',required=True)
    p.add_argument('--host',default='127.0.0.1')
    p.add_argument('--port',type=int,default=8000)
    a=p.parse_args()
    directory,run_id=verify_artifacts(a.artifacts)
    os.environ.update(PREFLIGHT_ARTIFACT_DIR=str(directory),PREFLIGHT_CKPT_PATH=str(directory/'codebert_v3.pt'),PREFLIGHT_CALIBRATION_PATH=str(directory/'calibration.json'),PREFLIGHT_ENABLE_LLM='0')
    from src.preflight.artifacts import load_models,paths_from_env
    cb,tf,xgb,params=load_models(*paths_from_env())
    if cb is None or tf is None or xgb is None or 'hybrid' not in params or cb.run_id!=run_id:
        raise RuntimeError('Full V3 hybrid did not load; refusing fallback')
    from src.preflight.predictor import predict
    result=predict('diff --git a/check.py b/check.py\n+def f():\n+    return 1\n',[])
    if result['model_mode']!='hybrid' or not result['probability_calibrated']:
        raise RuntimeError('Full V3 hybrid inference smoke test failed')
    print('Verified full V3 hybrid:',run_id,flush=True)
    import uvicorn
    uvicorn.run('api.main:app',host=a.host,port=a.port,workers=1)

if __name__=='__main__':main()
