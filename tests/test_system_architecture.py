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


def test_fullstack_tsx_api_service_db_fixture():
    s=snapshot([
        ('frontend/src/pages/OrdersPage.tsx',
         'import React, { useState } from "react";\n'
         'import { OrderCard } from "../components/OrderCard";\n'
         'import { fetchOrders } from "../api/ordersClient";\n'
         'export function OrdersPage() {\n'
         '  const [items] = useState<string[]>([]);\n'
         '  fetchOrders();\n'
         '  return <OrderCard items={items} />;\n'
         '}\n'),
        ('frontend/src/components/OrderCard.tsx',
         'import React from "react";\n'
         'export const OrderCard = ({ items }: { items: string[] }) => <div>{items.length}</div>;\n'),
        ('frontend/src/api/ordersClient.ts',
         'import axios from "axios";\n'
         'const client = axios.create({ baseURL: "http://localhost:8000/api/v1" });\n'
         'export function fetchOrders() { return client.get("/orders"); }\n'),
        ('backend/main.py',
         'from fastapi import FastAPI\n'
         'from backend.routes.orders import router as orders_router\n'
         'app = FastAPI()\n'
         'app.include_router(orders_router, prefix="/api/v1")\n'),
        ('backend/routes/orders.py',
         'from fastapi import APIRouter\n'
         'from backend.services.order_service import list_orders\n'
         'router = APIRouter()\n'
         '@router.get("/orders")\n'
         'def get_orders():\n'
         '    return list_orders()\n'),
        ('backend/services/order_service.py',
         'from backend.data.order_repo import load_orders\n'
         'def list_orders():\n'
         '    return load_orders()\n'),
        ('backend/data/order_repo.py',
         'import psycopg2\n'
         'from openai import OpenAI\n'
         'def load_orders():\n'
         '    return []\n'),
    ])
    a=architecture(s)['system']
    layers={n['layer'] for n in a['nodes']}
    assert {'client','api','service','data','external'} <= layers
    edge_kinds={e['kind'] for e in a['edges']}
    assert {'renders','HTTP','registers routes','calls','uses client'} <= edge_kinds
    assert a['requests'][0]['path']=='/api/v1/orders'
    assert a['requests'][0]['target_file']=='backend/routes/orders.py'
    assert any(n['label']=='PostgreSQL client' and n['layer']=='data' for n in a['nodes'])
    assert any(n['label']=='OpenAI-compatible client' and n['layer']=='external' for n in a['nodes'])
    assert all(e['basis'] in ('direct','inferred') and e['evidence'] for e in a['edges'])


def test_express_routes_middleware_and_comments_ignored():
    s=snapshot([
        ('server/index.ts',
         'import express from "express";\n'
         'import { authMiddleware } from "./middleware/auth";\n'
         'import { usersRouter } from "./routes/users";\n'
         'const app = express();\n'
         'app.use(authMiddleware);\n'
         'app.use("/api", usersRouter);\n'
         'app.listen(3000);\n'),
        ('server/middleware/auth.ts',
         'export function authMiddleware(req: any, res: any, next: any) { next(); }\n'),
        ('server/routes/users.ts',
         'import { Router } from "express";\n'
         'import { findUsers } from "../services/usersService";\n'
         '// fetch("/commented-out");\n'
         '/* import { fake } from "./missing-commented"; */\n'
         'export const usersRouter = Router();\n'
         'usersRouter.get("/users", async (req, res) => {\n'
         '  const rows = await findUsers();\n'
         '  return res.json(rows);\n'
         '});\n'),
        ('server/services/usersService.ts',
         'import { PrismaClient } from "@prisma/client";\n'
         'const db = new PrismaClient();\n'
         'export async function findUsers() { return db; }\n'),
        ('client/app.ts',
         'const API_BASE = "http://localhost:3000/api";\n'
         'export async function load() { return fetch(`${API_BASE}/users`); }\n'),
    ])
    a=architecture(s)['system']
    assert a['analysis']['parsers']['js_ts']=='tree-sitter'
    assert a['unresolved_dependencies']==[]
    assert a['requests'][0]['path']=='/api/users'
    assert a['requests'][0]['target_file']=='server/routes/users.ts'
    assert any(e['kind']=='registers middleware' for e in a['edges'])
    assert any(e['kind']=='registers routes' for e in a['edges'])
    assert any(n['label']=='Prisma ORM client' and n['layer']=='data' for n in a['nodes'])


def test_unresolved_unknown_circular_and_disconnected_detection():
    s=snapshot([
        ('app/__init__.py',''),
        ('app/a.py','from app.b import fb\nfrom app.missing_mod import Missing\ndef fa(): return fb()\n'),
        ('app/b.py','from app.a import fa\ndef fb(): return fa()\n'),
        ('app/orphan.py','def unused_helper():\n    return 42\n'),
        ('web/index.ts','import { ghost } from "./ghost";\nexport const x = ghost;\n'),
    ])
    a=architecture(s)['system']
    unknown_targets={u['target'] for u in a['unresolved_dependencies']}
    assert 'app.missing_mod.Missing' in unknown_targets
    assert './ghost' in unknown_targets
    assert all(u['status']=='unknown' for u in a['unresolved_dependencies'])
    assert not any('missing_mod' in n['label'].lower() or 'ghost' in n['label'].lower() for n in a['nodes'])
    assert any(c['kind']=='file' and {'app/a.py','app/b.py'} <= set(c['nodes']) for c in a['circular_dependencies'])
    assert any('app/orphan.py' in d['files'] for d in a['disconnected_components'])


def test_architecture_delta_tracks_cycles_unknowns_and_edges():
    from src.preflight.architecture import architecture_delta
    base=architecture(snapshot([
        ('app/__init__.py',''),
        ('app/a.py','from app.missing import X\ndef fa(): return 1\n'),
        ('app/b.py','def fb(): return 2\n'),
    ]))
    head=architecture(snapshot([
        ('app/__init__.py',''),
        ('app/a.py','from app.b import fb\ndef fa(): return fb()\n'),
        ('app/b.py','from app.a import fa\ndef fb(): return fa()\n'),
    ]))
    delta=architecture_delta(base,head)
    assert delta['coverage_complete']
    assert delta['added_relationships']>=1
    assert len(delta['added_cycles'])>=1
    assert len(delta['resolved_unknown_dependencies'])>=1


def test_bounded_performance_on_150_module_graph():
    import time
    items=[('app/__init__.py','')]
    for i in range(148):
        nxt=f'from app.m{i+1} import fn_{i+1}\n' if i<147 else ''
        items.append((f'app/m{i}.py',f'{nxt}def fn_{i}():\n    return {i}\n'))
    t0=time.perf_counter()
    a=architecture(snapshot(items))['system']
    elapsed=time.perf_counter()-t0
    assert elapsed<3.0
    assert len(a['nodes'])<=30



def test_concurrent_js_parses_preserve_independent_source_evidence():
    from concurrent.futures import ThreadPoolExecutor
    from src.preflight.architecture_js import extract_js_module
    def parse(i):
        result=extract_js_module('client.ts', f'import {{ f }} from "./module{i}";\nexport function run() {{ return f(); }}')
        return result['imports'][0]['target']
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert list(pool.map(parse,range(32)))==[f'./module{i}' for i in range(32)]
