from fastapi import FastAPI
from fastapi.testclient import TestClient
from api.repository_routes import router
import sys,types

def test_snapshot_api_with_model_stub(monkeypatch):
    # This unit test checks the route contract, not the separately tested production predictor.
    fake=types.ModuleType('src.preflight.predictor');fake.predict=lambda diff,files:{'failure_probability':.1,'probability_calibrated':True,'model_mode':'test-stub'}
    monkeypatch.setitem(sys.modules,'src.preflight.predictor',fake)
    app=FastAPI();app.include_router(router);c=TestClient(app)
    base=[{'path':'a.py','content':'def f():\n    return 1'},{'path':'b.py','content':'from a import f'}];head=[{'path':'a.py','content':'def g():\n    return 1'},base[1]]
    r=c.post('/api/repository/snapshots',json={'base':base,'head':head});assert r.status_code==200,r.text
    d=r.json();assert d['static_risk']=='High' and d['impacted_count']==1 and d['prediction']['model_mode']=='test-stub' and d['tree_comparison']['models']['random_forest']['negative_calibration_slope']
    r=c.post('/api/repository/snapshots',json={'base':base,'head':head,'head_omitted':1});assert r.status_code==200 and not r.json()['coverage']['complete_supported_scope'] and r.json()['prediction'] is None
    assert c.get('/api/repository/benchmark').json()['counts']['test']==581


def test_research_evidence_is_measured():
    app=FastAPI();app.include_router(router);r=TestClient(app).get('/api/repository/evidence')
    assert r.status_code==200
    d=r.json();assert d['repository_holdout']['counts']['test']['rows']==749
    assert d['context_pilot']['mining']['accepted']==60 and d['context_pilot']['context']['counts']['accepted']==12


def test_calibration_followup_preserves_raw_ranking():
    app=FastAPI();app.include_router(router);r=TestClient(app).get('/api/repository/calibration-followup')
    assert r.status_code==200
    d=r.json();assert d['counts']['test']==581
    for m in d['models'].values():
        assert m['calibration']['a']>0
        assert abs(m['raw_roc_auc']-m['roc_auc'])<1e-10


def test_domain_candidate_report_is_research_only():
    app=FastAPI();app.include_router(router);r=TestClient(app).get('/api/repository/domain-candidate-evaluation')
    assert r.status_code==200
    d=r.json();assert d['source_run']=='48723748820' and d['status']=='trained research candidate; not promoted'
    assert d['counts']['development']['n']==593 and d['counts']['holdout']['n']==116
    assert set(d['counts']['development']['repositories']).isdisjoint(d['counts']['holdout']['repositories'])
    for name in ('random_forest_candidate','xgboost_candidate'):
        m=d['models'][name]['holdout'];assert m['confusion_matrix'][1]==[4,34] and m['false_positive_rate']>.6
