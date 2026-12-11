from src.preflight.repository import snapshot,from_zip
from src.preflight.architecture import architecture
import io,zipfile

def test_real_frontend_api_call_and_client():
    s=snapshot([
        ('frontend/script.js','fetch("/run-tests", { method: "POST" })'),
        ('backend/main.py','from fastapi import FastAPI\nfrom backend.runner import run\napp=FastAPI()\n@app.post("/run-tests")\ndef handle():\n return run()\n'),
        ('backend/runner.py','from selenium import webdriver\ndef run():\n return webdriver.Chrome()\n'),
    ])
    a=architecture(s)['system']
    assert a['requests'][0]['path']=='/run-tests'
    assert a['requests'][0]['target_file']=='backend/main.py'
    assert a['requests'][0]['handler']=='handle'
    assert a['requests'][0]['handler_calls'][0]['symbol']=='run'
    assert 'handle' in a['summary']
    assert {'HTTP','calls','uses client'} <= {e['kind'] for e in a['edges']}
    assert any(n['label']=='Browser automation' for n in a['nodes'])
    assert all(e['evidence'] for e in a['edges'])

def test_router_prefix_and_template():
    template='this.API_BASE = "http://localhost:8000/api/v1";\nfetch(\x60'+chr(36)+'{this.API_BASE}/chat/'+chr(36)+'{chatId}\x60);\nfetch("/unknown");'
    s=snapshot([
        ('app.js',template),
        ('main.py','from fastapi import FastAPI\nfrom app.routes import router as chat\napp=FastAPI()\napp.include_router(chat,prefix="/api/v1")'),
        ('app/routes.py','from fastapi import APIRouter\nrouter=APIRouter(prefix="/chat")\n@router.get("/{id}")\ndef get_chat(): pass'),
    ])
    a=architecture(s)['system']
    assert a['requests'][0]['path']=='/api/v1/chat/{id}'
    assert len(a['unmatched_requests'])==1
    assert any(e['kind']=='registers routes' for e in a['edges'])

def test_architecture_html_separate_from_scan_scope():
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        z.writestr('repo/index.html','<script src="app.js"></script>')
        z.writestr('repo/app.js','console.log("ready")')
    s=from_zip(b.getvalue())
    assert list(s.files)==['app.js'] and s.eligible==1
    a=architecture(s)['system']
    assert a['extra_html_files']==1
    assert any(n['layer']=='client' and 'index.html' in n['files'] and 'app.js' in n['files'] for n in a['nodes'])

def test_unknown_remote_url_does_not_get_fabricated_local_edge():
    s=snapshot([('frontend/script.js','fetch("https://example.com/run-tests");'),('main.py','from fastapi import FastAPI\napp=FastAPI()\n@app.get("/run-tests")\ndef handle(): pass')])
    a=architecture(s)['system']
    assert not a['requests']
    assert not any(e['kind']=='HTTP' for e in a['edges'])


def test_architecture_delta_partial_scope_never_claims_removal():
    from src.preflight.architecture import architecture,architecture_delta
    from src.preflight.repository import snapshot
    a=architecture(snapshot([('main.py','from fastapi import FastAPI\napp=FastAPI()\n@app.get("/x")\ndef x(): pass')]))
    b=architecture(snapshot([],skipped={'file_size':1}))
    r=architecture_delta(a,b)
    assert not r['coverage_complete'] and r['removed_routes']==[] and r['removed_relationships'] is None
