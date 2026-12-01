from pathlib import Path
import numpy as np
from fastapi.testclient import TestClient
from src.preflight.portable_tfidf import PortableTfidf, feature_key
from api.main import app


def test_portable_tfidf(tmp_path):
    path=tmp_path/'tfidf.npz'; np.savez(path,keys=np.array([feature_key('import')],dtype=np.uint64),idf=[2.],coef=[1.],bias=-1.)
    model=PortableTfidf(path)
    assert abs(model.predict_proba(['import import'])[0,1]-.5)<1e-10
    assert model.predict_proba(['other'])[0,1]<.5


def test_deployed_baselines(monkeypatch):
    root=Path(__file__).resolve().parents[1]/'demo-models'
    monkeypatch.setenv('PREFLIGHT_ARTIFACT_DIR',str(root)); monkeypatch.setenv('PREFLIGHT_CALIBRATION_PATH',str(root/'calibration.json')); monkeypatch.setenv('PREFLIGHT_CKPT_PATH',str(root/'missing.pt'))
    c=TestClient(app); health=c.get('/health/models').json()
    assert health['loaded']['tfidf'] and health['loaded']['xgboost']
    d=c.get('/health/demo').json(); assert d['bad']['model_mode']=='tfidf' and d['bad']['calibrated']; assert d['bad']['findings']>d['fixed']['findings']==0
    assert c.get('/api/metrics').json()['models']['tfidf']['roc_auc']>.7
    assert c.get('/api/research').json()['calibration_validation']['models']['tfidf']['raw_brier']>.12
