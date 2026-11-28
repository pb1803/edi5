import os
from pathlib import Path
import subprocess
import pytest
from fastapi.testclient import TestClient
from api.main import app
from src.preflight.diffs import chunks, added_lines, token_windows
from src.preflight.calibration import calibrate, fit_platt
from scripts import preflight_check as client

@pytest.fixture(autouse=True)
def no_models(monkeypatch,tmp_path):
    monkeypatch.setenv('PREFLIGHT_ARTIFACT_DIR',str(tmp_path/'missing'))
    monkeypatch.setenv('PREFLIGHT_CKPT_PATH',str(tmp_path/'missing.pt'))
    monkeypatch.setenv('PREFLIGHT_ENABLE_LLM','0')
    monkeypatch.delenv('PREFLIGHT_CALIBRATION_PATH',raising=False)

api=TestClient(app)

def test_health():
    r=api.get('/health'); assert r.status_code==200 and r.json()['checkpoint_present'] is False

def test_high_risk():
    r=api.post('/predict',json={'diff':'diff --git a/main.py b/main.py\n+++ b/main.py\n@@ -3 +3,2 @@\n+<<<<<<< ours\n+import '})
    d=r.json(); assert r.status_code==200 and d['risk_level']=='High' and d['model_mode']=='heuristic'
    assert d['probability_calibrated'] is False and d['breakdown']['codebert'] is None
    assert d['errors'][0]['line']==3 and d['errors'][0]['file']=='main.py'
    assert 0<=d['failure_probability']<=1

def test_clean():
    d=api.post('/predict',json={'diff':'+return 1'}).json(); assert d['risk_level']=='Low' and not d['errors']

@pytest.mark.parametrize('payload,status', [({'diff':''},400),({'diff':'   '},400),({'diff':None},422),({},422),({'diff':42},422),({'diff':'x','files':[{'path':'a.py'}]},422)])
def test_invalid(payload,status): assert api.post('/predict',json=payload).status_code==status

def test_full_source_syntax():
    d=api.post('/predict',json={'diff':'','files':[{'path':'app.py','content':'def f(:\n    pass'}]}).json()
    assert d['risk_level']=='High' and any(f['rule']=='python-syntax' for f in d['errors'])

def test_workflow():
    d=api.post('/static',json={'diff':'','files':[{'path':'.github/workflows/a.yml','content':'jobs:\n  test:\n    needs: missing'}]}).json()
    assert any(f['rule']=='workflow-needs' for f in d['errors'])

def test_no_execution(tmp_path):
    p=tmp_path/'should-not-exist'
    api.post('/predict',json={'diff':'','files':[{'path':'evil.py','content':f'open({str(p)!r}, "w").write("oops")'}]})
    assert not p.exists()

def test_chunks():
    assert chunks(list(range(10)),4,2)==[[0,1,2,3],[2,3,4,5],[4,5,6,7],[6,7,8,9]]
    assert chunks([],4,2)==[[]]
    with pytest.raises(ValueError): chunks([1],4,4)

def test_chunk_coverage():
    class Tok:
        def num_special_tokens_to_add(self,pair=False): return 2
        def encode(self,text,add_special_tokens=False): return list(range(100))
    ws,total=token_windows(Tok(),'x',max_length=12,overlap=2,max_chunks=3)
    assert total>3 and ws[0][0]==0 and ws[-1][-1]==99

def test_calibration():
    assert 0<calibrate(0,{'a':1,'b':0})<.001
    p=fit_platt([.1,.2,.8,.9],[0,0,1,1]); assert calibrate(.1,p)<calibrate(.9,p)

def test_legacy_unavailable(): assert api.get('/api/stats').status_code==200

def test_real_pr_diff(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    def g(*a): return subprocess.check_output(['git',*a],text=True).strip()
    g('init','-b','main'); g('config','user.email','test@example.invalid');g('config','user.name','Test')
    Path('a.py').write_text('x=1\n');g('add','.');g('commit','-m','base');base=g('rev-parse','HEAD')
    g('switch','-c','pr');Path('a.py').write_text('x=2\n');g('add','.');g('commit','-m','one')
    Path('b.py').write_text('y=3\n');g('add','.');g('commit','-m','two');head=g('rev-parse','HEAD')
    g('switch','main');Path('base.txt').write_text('unrelated');g('add','.');g('commit','-m','base moves');latest=g('rev-parse','HEAD')
    diff=client.pr_diff(latest,head); assert '+x=2' in diff and '+y=3' in diff and 'base.txt' not in diff
    assert {f['path'] for f in client.full_files(latest,head)}=={'a.py','b.py'}

def test_client_no_url(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path);monkeypatch.delenv('PREFLIGHT_API_URL',raising=False);monkeypatch.delenv('GITHUB_EVENT_PATH',raising=False)
    monkeypatch.setattr(client,'pr_diff',lambda *a:'+x=1'); assert client.main()==0 and 'set PREFLIGHT_API_URL' in Path('comment.txt').read_text()

def test_client_timeout(tmp_path,monkeypatch):
    import requests
    monkeypatch.chdir(tmp_path);monkeypatch.setenv('PREFLIGHT_API_URL','http://localhost:8000');monkeypatch.delenv('GITHUB_EVENT_PATH',raising=False)
    monkeypatch.setattr(client,'pr_diff',lambda *a:'+x=1');monkeypatch.setattr(client,'full_files',lambda *a:[])
    def timeout(*a,**k):raise requests.Timeout()
    monkeypatch.setattr(client.requests,'post',timeout);assert client.main()==0 and 'unavailable' in Path('comment.txt').read_text()

def test_removed_lines_not_flagged():
    assert not api.post('/predict',json={'diff':'diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-os.system("x")\n+x=1'}).json()['errors']

def test_dependency_hint():
    d=api.post('/predict',json={'diff':'','files':[{'path':'app.py','content':'import requests\nimport os\nimport yaml'}, {'path':'requirements.txt','content':'PyYAML==6.0.3'}]}).json()
    hints=[x for x in d['errors'] if x['rule']=='possibly-missing-dependency']
    assert len(hints)==1 and 'requests' in hints[0]['message']

def test_dataset_validation(tmp_path):
    from src.preflight.dataset import load_split
    (tmp_path/'train_model.jsonl').write_text('{"label":1,"diff_text":"+x=1"}\n')
    assert load_split(tmp_path,'train')==(['+x=1'],[1])
    with pytest.raises(ValueError):load_split(tmp_path,'unknown')


def test_metrics_without_models():
    data=api.get('/api/metrics').json()
    assert data['metrics_source']=='published_cpu_baseline'
    assert data['counts']['test']==581 and 'hybrid' not in data['models']


def test_metrics_prefer_configured_run(tmp_path,monkeypatch):
    import json
    tmp_path.joinpath('metrics.json').write_text(json.dumps({'available':True,'models':{'hybrid':{'roc_auc':.8}}}))
    monkeypatch.setenv('PREFLIGHT_ARTIFACT_DIR',str(tmp_path))
    data=api.get('/api/metrics').json()
    assert data['metrics_source']=='configured_run' and 'hybrid' in data['models']
