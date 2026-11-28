import json
import sys
from types import SimpleNamespace
import numpy as np
import pytest
import joblib
from fastapi.testclient import TestClient
from api.main import app
from src.preflight.artifacts import load_models,paths_from_env,sha256_file
from src.preflight.calibration import calibrate,select_calibration
from src.preflight.codebert import checkpoint_config
from src.preflight.evaluation import metrics,score_models,evaluate_scores
from src.preflight.diffs import token_windows


class FixedModel:
    def predict_proba(self,items): return np.tile([.2,.8],(len(items),1))


@pytest.fixture(autouse=True)
def clean_cache(monkeypatch,tmp_path):
    load_models.cache_clear()
    monkeypatch.setenv('PREFLIGHT_ARTIFACT_DIR',str(tmp_path))
    for k in ('PREFLIGHT_CKPT_PATH','PREFLIGHT_CALIBRATION_PATH','PREFLIGHT_MODEL_NAME'):
        monkeypatch.delenv(k,raising=False)
    monkeypatch.setenv('PREFLIGHT_ENABLE_LLM','0')
    yield
    load_models.cache_clear()


def test_explicit_paths(monkeypatch,tmp_path):
    monkeypatch.delenv('PREFLIGHT_ARTIFACT_DIR')
    monkeypatch.setenv('PREFLIGHT_CKPT_PATH',str(tmp_path/'custom.pt'))
    monkeypatch.setenv('PREFLIGHT_CALIBRATION_PATH',str(tmp_path/'params.json'))
    assert paths_from_env()[:3]==(str(tmp_path),str(tmp_path/'custom.pt'),str(tmp_path/'params.json'))


def test_calibrated_checkpoint_and_mismatched_artifact(monkeypatch,tmp_path):
    import src.preflight.codebert as module
    class FakeCodeBERT:
        legacy=False; run_id='test-run'
        def __init__(self,*a): pass
        def score(self,text): return .6,2,3
    monkeypatch.setattr(module,'CodeBERT',FakeCodeBERT)
    ckpt=tmp_path/'custom.pt'; ckpt.write_bytes(b'fake-checkpoint')
    tf=tmp_path/'tfidf.joblib'; joblib.dump(FixedModel(),tf)
    cp=tmp_path/'params.json'; cp.write_text(json.dumps({'_meta':{'run_id':'test-run','hybrid':'mean_codebert_tfidf','sha256':{'codebert':sha256_file(ckpt),'tfidf':sha256_file(tf)}},'hybrid':{'method':'platt','a':1,'b':-1,'threshold':.2}}))
    monkeypatch.setenv('PREFLIGHT_CKPT_PATH',str(ckpt)); monkeypatch.setenv('PREFLIGHT_CALIBRATION_PATH',str(cp))
    client=TestClient(app); d=client.post('/predict',json={'diff':'+x=1'}).json()
    assert d['model_mode']=='hybrid' and d['probability_calibrated'] and d['calibration_method']=='platt'
    assert d['failure_probability']==pytest.approx(calibrate(.7,{'a':1,'b':-1}),abs=1e-5)
    assert d['coverage']=={'used':2,'total':3,'legacy':False}
    assert client.get('/health/models').json()['loaded']['codebert']
    ckpt.write_bytes(b'other'); load_models.cache_clear()
    d=client.post('/predict',json={'diff':'+x=1'}).json()
    assert not d['probability_calibrated'] and d['failure_probability']==.7


@pytest.mark.parametrize('bad',[{'a':float('nan'),'b':0},{'method':'temperature','temperature':0}, {'a':1,'b':0,'threshold':2},'bad'])
def test_invalid_calibration_falls_back(tmp_path,bad):
    joblib.dump(FixedModel(),tmp_path/'tfidf.joblib')
    (tmp_path/'calibration.json').write_text(json.dumps({'tfidf':bad}))
    d=TestClient(app).post('/predict',json={'diff':'+x=1'}).json()
    assert d['model_mode']=='tfidf' and not d['probability_calibrated'] and d['failure_probability']==.8


def test_legacy_calibration_compatible(tmp_path):
    joblib.dump(FixedModel(),tmp_path/'tfidf.joblib')
    (tmp_path/'calibration.json').write_text(json.dumps({'tfidf':{'a':1,'b':-1,'threshold':.2}}))
    assert TestClient(app).post('/predict',json={'diff':'+x=1'}).json()['probability_calibrated']


def test_checkpoint_config():
    assert checkpoint_config({'a':1})['legacy']
    assert checkpoint_config({'state_dict':{},'max_chunks':8,'aggregation':'max'})['max_chunks']==8
    with pytest.raises(ValueError): checkpoint_config({'state_dict':{},'max_chunks':0})
    with pytest.raises(ValueError): checkpoint_config({'state_dict':{},'model_name':'other'})


def test_cv_and_metrics():
    y=[0,1]*12; scores=[.2,.7]*12
    cfg,comparison=select_calibration(scores,y)
    assert comparison['folds']==3 and set(comparison['candidates'])=={'identity','temperature','platt'}
    assert 0<=cfg['threshold']<=1
    result=metrics(y,scores,.5,[1]*len(y))
    assert result['confusion_matrix']==[[12,0],[0,12]] and result['roc_auc']==1 and result['pr_auc']==1
    assert result['latency_ms']['p95']==1 and result['average_precision']==1
    predictions,latency=score_models({'tfidf':FixedModel()},['x','y'],True)
    assert len(latency['tfidf'])==2 and predictions['tfidf'].tolist()==[.8,.8]
    assert evaluate_scores([0,1],predictions,{},latency)['tfidf']['calibration_available'] is False


def test_invalid_window_cap():
    with pytest.raises(ValueError): token_windows(None,'x',max_chunks=0)


def test_real_torch_checkpoint_loading_and_pooling(monkeypatch,tmp_path):
    torch=pytest.importorskip('torch')
    from src.preflight.codebert import CodeBERT,aggregate_logits
    class Tok:
        pad_token_id=0
        def num_special_tokens_to_add(self,pair=False): return 2
        def encode(self,text,add_special_tokens=False): return list(range(1,13))
        def build_inputs_with_special_tokens(self,w): return [99,*w,98]
    class Tiny(torch.nn.Module):
        def __init__(self): super().__init__(); self.weight=torch.nn.Parameter(torch.tensor(1.))
        def forward(self,input_ids,attention_mask):
            z=attention_mask.sum(1).float()*self.weight
            return SimpleNamespace(logits=torch.stack([z*0,z],dim=1))
    fake=SimpleNamespace(AutoTokenizer=SimpleNamespace(from_pretrained=lambda n:Tok()),AutoConfig=SimpleNamespace(from_pretrained=lambda *a,**k:None),AutoModelForSequenceClassification=SimpleNamespace(from_config=lambda c:Tiny()))
    monkeypatch.setitem(sys.modules,'transformers',fake)
    path=tmp_path/'tiny.pt'; torch.save({'state_dict':Tiny().state_dict(),'run_id':'tiny','max_chunks':8,'aggregation':'mean','max_length':8,'overlap':2},path)
    cb=CodeBERT(path,device='cpu'); p,used,total=cb.score('diff')
    assert cb.run_id=='tiny' and used==total==3 and .99<p<1
    x=torch.tensor([[0.,1.],[2.,5.]])
    assert aggregate_logits(x,'mean').tolist()==[1.,3.]
    assert aggregate_logits(x,'max').tolist()==[0.,3.]
