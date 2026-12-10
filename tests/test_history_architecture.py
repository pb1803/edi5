from src.preflight.repository import snapshot,compare
from src.preflight.security_review import compare_security
from src.preflight.history import analyze_history,validate_chain
from src.preflight.architecture import architecture
import pytest

def snap(api,consumer='from service import run\n'):
    return snapshot([('service.py',api),('app.py',consumer)])
def rep(a,b):
    return {**compare(a,b),'security_review':compare_security(a,b)}
def row(i):return {'sha':str(i)*40,'base':str(i-1)*40,'message':str(i),'date':''}
def test_removed_symbol_persists_then_resolves():
    good=snap('def run():\n return 1\n')
    broken=snap('def execute():\n return 1\n')
    unrelated=snap('def execute():\n return 2\n')
    fixed=snap('def execute():\n return 2\n','from service import execute\n')
    r=analyze_history([(row(1),good,broken),(row(2),broken,unrelated),(row(3),unrelated,fixed)],rep)
    assert r['commits'][0]['active_high']==1
    assert r['commits'][1]['active_high']==1
    assert r['commits'][2]['active_high']==0
    assert not r['active_issues'] and r['resolved_issues'][0]['resolved_sha']==row(3)['sha']
def test_partial_does_not_clear():
    good=snap('def run():\n return 1\n')
    bad=snap('def execute():\n return 1\n')
    partial=snapshot([('service.py','def execute():\n return 1\n')],skipped={'file_count':1})
    r=analyze_history([(row(1),good,bad),(row(2),bad,partial)],rep)
    assert r['active_issues'][0]['status']=='unverified'
def test_architecture_uses_real_source():
    s=snapshot([('app/main.py','from fastapi import FastAPI\nfrom app.service import run\napp=FastAPI()\n@app.get("/")\ndef root():\n return run()'),('app/service.py','def run():\n return 1')])
    a=architecture(s)
    assert a['technologies'][0]['name']=='FastAPI'
    assert a['routes'][0]['path']=='/'
    assert {'dependency':'app/service.py','consumer':'app/main.py'} in a['edges']
def test_pinned_chain():
    assert len(validate_chain([row(2),row(1)],2))==2
    with pytest.raises(ValueError):validate_chain([row(3),row(1)],2)
