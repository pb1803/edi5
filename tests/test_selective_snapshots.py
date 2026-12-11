import hashlib
import json
import time
import pytest
from src.preflight import github_snapshot as g
from src.preflight.repository import compare

def oid(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def test_selective_source_ignores_assets_and_reuses_verified_blobs(monkeypatch):
    content=b"import 'service.dart';\n"
    blob=oid(content); calls=[]
    def request(session,url,limit,deadline):
        calls.append((url,session.headers.get('Authorization')))
        if '/git/trees/' in url:
            return json.dumps({'truncated':False,'tree':[
                {'path':'assets/model.glb','type':'blob','mode':'100644','sha':'a'*40,'size':40_000_000},
                {'path':'lib/main.dart','type':'blob','mode':'100644','sha':blob,'size':len(content)},
                {'path':'lib/oversize.dart','type':'blob','mode':'100644','sha':'b'*40,'size':100001}
            ]}).encode()
        if url=='https://api.github.com/repos/owner/repo':return b'{"private":false}'
        assert url.startswith('https://raw.githubusercontent.com/')
        assert session.headers.get('Authorization') is None
        return content
    monkeypatch.setenv('PREFLIGHT_GITHUB_TOKEN','fake-test-token')
    monkeypatch.setattr(g,'request',request)
    reader=g.SourceSnapshots('owner/repo',time.monotonic()+10)
    a=reader.read('1'*40);b=reader.read('2'*40)
    assert a.files=={'lib/main.dart':content.decode()}
    assert a.skipped=={'file_size':1} and not a.complete
    assert len(a.inventory)==2
    assert compare(a,b)['changed_count']==0
    assert len([x for x in calls if 'raw.githubusercontent' in x[0]])==1
    assert all('model.glb' not in x[0] for x in calls)

def test_selective_rejects_incomplete_tree_and_wrong_blob(monkeypatch):
    def req(session,url,limit,deadline):
        if '/git/trees/' in url:return b'{"truncated":true,"tree":[]}'
        return b'{"private":false}'
    monkeypatch.setattr(g,'request',req)
    with pytest.raises(ValueError,match='tree incomplete'):
        g.SourceSnapshots('owner/repo',time.monotonic()+10).read('1'*40)
    def bad(session,url,limit,deadline):
        if '/git/trees/' in url:
            return json.dumps({'truncated':False,'tree':[{'path':'main.dart','type':'blob','mode':'100644','sha':'a'*40,'size':1}]}).encode()
        if url.startswith('https://raw.'):return b'x'
        return b'{"private":false}'
    monkeypatch.setattr(g,'request',bad)
    with pytest.raises(ValueError,match='No supported source'):
        g.SourceSnapshots('owner/repo',time.monotonic()+10).read('1'*40)
