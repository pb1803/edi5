"""Source-grounded application architecture; no runtime/deployment claims."""
from __future__ import annotations

import ast
import hashlib
import json
import posixpath
import re
import sys
from collections import defaultdict
from pathlib import PurePosixPath
from urllib.parse import urlsplit

import networkx as nx

from .architecture_js import TREE_SITTER_AVAILABLE, extract_js_module

LAYERS = [
    ('client', 'Presentation'),
    ('api', 'API & entry points'),
    ('service', 'Application services'),
    ('data', 'Data & model services'),
    ('external', 'External integrations'),
]

# Keep graph analysis bounded even when source contains many repeated imports/routes.
MAX_FILE_EDGES = 6000
MAX_ROUTES = 500
MAX_HTTP_REQUESTS = 500

CLIENTS = {
    'sqlalchemy': ('sql', 'SQL database interface', 'data'),
    'sqlmodel': ('sql', 'SQL database interface', 'data'),
    'sqlite3': ('sqlite', 'SQLite', 'data'),
    'psycopg': ('postgres', 'PostgreSQL client', 'data'),
    'psycopg2': ('postgres', 'PostgreSQL client', 'data'),
    'asyncpg': ('postgres', 'PostgreSQL async client', 'data'),
    'pymongo': ('mongo', 'MongoDB client', 'data'),
    'motor': ('mongo', 'MongoDB async client', 'data'),
    'pymysql': ('mysql', 'MySQL client', 'data'),
    'mysql': ('mysql', 'MySQL client', 'data'),
    'peewee': ('peewee', 'Peewee ORM', 'data'),
    'tortoise': ('tortoise', 'Tortoise ORM', 'data'),
    'prisma': ('prisma', 'Prisma client', 'data'),
    'redis': ('redis', 'Redis client', 'data'),
    'aioredis': ('redis', 'Redis async client', 'data'),
    'pymemcache': ('memcache', 'Memcached client', 'data'),
    'diskcache': ('diskcache', 'Disk cache', 'data'),
    'qdrant_client': ('qdrant', 'Qdrant vector store', 'data'),
    'chromadb': ('chroma', 'Chroma vector store', 'data'),
    'faiss': ('faiss', 'FAISS vector index', 'data'),
    'pinecone': ('pinecone', 'Pinecone vector store', 'data'),
    'weaviate': ('weaviate', 'Weaviate vector store', 'data'),
    'lancedb': ('lancedb', 'LanceDB vector store', 'data'),
    'google.generativeai': ('gemini', 'Gemini AI client', 'external'),
    'google.genai': ('gemini', 'Gemini AI client', 'external'),
    'openai': ('openai', 'OpenAI-compatible client', 'external'),
    'anthropic': ('anthropic', 'Anthropic client', 'external'),
    'cohere': ('cohere', 'Cohere AI client', 'external'),
    'mistralai': ('mistral', 'Mistral AI client', 'external'),
    'ollama': ('ollama', 'Ollama model client', 'external'),
    'huggingface_hub': ('huggingface', 'Hugging Face client', 'external'),
    'langchain': ('langchain', 'LangChain', 'external'),
    'llama_index': ('llamaindex', 'LlamaIndex', 'external'),
    'selenium': ('browser', 'Browser automation', 'external'),
    'playwright': ('browser', 'Browser automation', 'external'),
    'supabase': ('supabase', 'Supabase client', 'external'),
    'firebase_admin': ('firebase', 'Firebase Admin SDK', 'external'),
    'stripe': ('stripe', 'Stripe client', 'external'),
    'boto3': ('aws', 'AWS SDK', 'external'),
    'google.cloud.storage': ('gcs', 'Google Cloud Storage client', 'external'),
    'azure.storage.blob': ('azure-blob', 'Azure Blob Storage client', 'external'),
    'minio': ('minio', 'MinIO object storage client', 'external'),
    'torch': ('torch', 'PyTorch library', 'data'),
    'transformers': ('transformers', 'Transformer model library', 'data'),
    'xgboost': ('xgb', 'XGBoost library', 'data'),
    'sklearn': ('sklearn', 'Scikit-learn library', 'data'),
}

JS_CLIENTS = {
    'axios': ('http-client', 'HTTP client', 'client'),
    'openai': ('openai', 'OpenAI-compatible client', 'external'),
    '@anthropic-ai/sdk': ('anthropic', 'Anthropic client', 'external'),
    '@google/generative-ai': ('gemini', 'Gemini AI client', 'external'),
    '@google/genai': ('gemini', 'Gemini AI client', 'external'),
    '@supabase/supabase-js': ('supabase', 'Supabase client', 'external'),
    'firebase': ('firebase', 'Firebase client', 'external'),
    'firebase-admin': ('firebase', 'Firebase Admin SDK', 'external'),
    'mongoose': ('mongo', 'MongoDB client', 'data'),
    'mongodb': ('mongo', 'MongoDB client', 'data'),
    'pg': ('postgres', 'PostgreSQL client', 'data'),
    'mysql2': ('mysql', 'MySQL client', 'data'),
    'better-sqlite3': ('sqlite', 'SQLite client', 'data'),
    'sqlite3': ('sqlite', 'SQLite client', 'data'),
    'typeorm': ('typeorm', 'TypeORM', 'data'),
    'sequelize': ('sequelize', 'Sequelize ORM', 'data'),
    'drizzle-orm': ('drizzle', 'Drizzle ORM', 'data'),
    'knex': ('knex', 'Knex SQL query builder', 'data'),
    'ioredis': ('redis', 'Redis client', 'data'),
    'redis': ('redis', 'Redis client', 'data'),
    '@upstash/redis': ('redis', 'Upstash Redis client', 'data'),
    '@prisma/client': ('prisma', 'Prisma ORM client', 'data'),
    '@qdrant/js-client-rest': ('qdrant', 'Qdrant vector store', 'data'),
    'chromadb': ('chroma', 'Chroma vector store', 'data'),
    '@pinecone-database/pinecone': ('pinecone', 'Pinecone vector store', 'data'),
    '@aws-sdk/client-s3': ('aws-s3', 'AWS S3 client', 'external'),
    '@google-cloud/storage': ('gcs', 'Google Cloud Storage client', 'external'),
    '@azure/storage-blob': ('azure-blob', 'Azure Blob Storage client', 'external'),
    'minio': ('minio', 'MinIO object storage client', 'external'),
    'langchain': ('langchain', 'LangChain', 'external'),
    '@langchain/core': ('langchain', 'LangChain', 'external'),
    '@huggingface/inference': ('huggingface', 'Hugging Face inference client', 'external'),
    'ollama': ('ollama', 'Ollama model client', 'external'),
    'stripe': ('stripe', 'Stripe client', 'external'),
    'playwright': ('browser', 'Browser automation', 'external'),
    'puppeteer': ('browser', 'Browser automation', 'external'),
}

CODE = ('.py', '.pyi', '.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs', '.html')
JS_FILES = ('.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs')
JS_RESOLVE_EXTS = ('.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.json')
ASSET_EXTS = (
    '.css', '.scss', '.sass', '.less', '.svg', '.png', '.jpg', '.jpeg',
    '.gif', '.webp', '.ico', '.woff', '.woff2', '.ttf', '.eot', '.wasm', '.html',
)
HTTP = {'get', 'post', 'put', 'patch', 'delete', 'options', 'head'}
SAFE = re.compile(r'^/[A-Za-z0-9_./{}:\-]*$')
SCRIPT = re.compile(r'<script\b[^>]*\bsrc\s*=\s*["\x27]([^"\x27]+)["\x27]', re.I)

FRONT_DIRS = {'frontend', 'web', 'ui', 'client', 'clients', 'pages', 'views', 'screens', 'components', 'static'}
PAGE_DIRS = {'pages', 'views', 'screens', 'app'}
API_DIRS = {'api', 'apis', 'http'}
ROUTE_DIRS = {'routes', 'route', 'routers', 'router', 'endpoints'}
CONTROLLER_DIRS = {'controllers', 'controller', 'handlers', 'handler'}
MIDDLEWARE_DIRS = {'middleware', 'middlewares'}
SERVICE_DIRS = {'services', 'service', 'usecases', 'usecase', 'domain', 'business', 'logic', 'rag'}
DATA_DIRS = {'db', 'database', 'models', 'model', 'repositories', 'repository', 'storage', 'schemas', 'schema', 'vectorstore'}


def literal(n):
    return n.value if isinstance(n, ast.Constant) and isinstance(n.value, str) else None


def kw(n, k):
    return next((literal(x.value) for x in n.keywords if x.arg == k), None)


def _dotted(node) -> str | None:
    parts = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return '.'.join(reversed(parts))
    return None


def route(raw):
    if not raw or len(raw) > 200:
        return None
    try:
        p = urlsplit(raw)
    except ValueError:
        return None
    if p.scheme not in ('', 'http', 'https') or p.username or p.password:
        return None
    return p.path if SAFE.fullmatch(p.path) else None


def join(a, b):
    return route((a or '').rstrip('/') + '/' + (b or '').lstrip('/'))


def _match_score(req_path: str, route_path: str) -> int | None:
    """Return wildcard penalty (0 = exact structural match) or None if incompatible."""
    x, y = req_path.strip('/').split('/'), route_path.strip('/').split('/')
    if len(x) != len(y):
        return None
    def is_var(v: str) -> bool:
        return bool(re.fullmatch(r'\{[^{}]+\}|:[A-Za-z_$][\w$]*', v))
    score = 0
    for p, q in zip(x, y):
        if p == q and not is_var(p):
            continue
        if is_var(p) and is_var(q):
            continue
        if not is_var(p) and is_var(q):
            score += 1
            continue
        return None
    return score


def excluded(p):
    pp = PurePosixPath(p)
    return bool(set(pp.parts) & {'test', 'tests', '__tests__', 'docs', 'examples', '.github', 'scripts', 'notebooks'}) or pp.name.startswith('conftest.') or pp.name.endswith(('_test.py', '.test.js', '.test.ts', '.test.tsx', '.spec.js', '.spec.ts', '.spec.tsx'))


def _is_test_only_file(p: str, referenced_files: set[str]) -> bool:
    """Exclude test_* files unless non-test application source imports them (e.g. backend/test_runner.py)."""
    name = PurePosixPath(p).name
    return name.startswith('test_') and p not in referenced_files


def _is_trivial_init(path: str, tree: ast.AST | None) -> bool:
    """Return True if __init__.py contains only docstring/pass/empty statements."""
    if PurePosixPath(path).name not in ('__init__.py', '__init__.pyi'):
        return False
    if tree is None:
        return True
    for stmt in getattr(tree, 'body', []):
        if isinstance(stmt, ast.Pass):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        return False
    return True


def title(p):
    pp = PurePosixPath(p)
    name = pp.stem.replace('_', ' ').replace('-', ' ')
    return ' / '.join(pp.parts[-2:]) if name in ('main', 'app', 'index', 'server') else name.title()


def _tsconfig_aliases(files: dict[str, str]) -> list[tuple[str, str]]:
    """Extract literal path prefix aliases from tsconfig.json / jsconfig.json if present."""
    aliases: list[tuple[str, str]] = []
    for cfg in ('tsconfig.json', 'jsconfig.json', 'frontend/tsconfig.json'):
        raw = files.get(cfg)
        if not raw:
            continue
        try:
            # Strip simple /* */ and // comments only when valid JSON fails
            try:
                doc = json.loads(raw)
            except ValueError:
                cleaned = re.sub(r'//[^\n]*|/\*[\s\S]*?\*/', '', raw)
                doc = json.loads(cleaned)
            opts = doc.get('compilerOptions', {}) if isinstance(doc, dict) else {}
            base_url = opts.get('baseUrl', '.')
            cfg_dir = posixpath.dirname(cfg)
            root_dir = posixpath.normpath(posixpath.join(cfg_dir, base_url)) if cfg_dir else posixpath.normpath(base_url)
            if root_dir == '.':
                root_dir = ''
            paths = opts.get('paths', {})
            if isinstance(paths, dict):
                for pat, targets in paths.items():
                    if isinstance(pat, str) and pat.endswith('/*') and isinstance(targets, list) and targets and isinstance(targets[0], str):
                        t0 = targets[0].removesuffix('/*').lstrip('./')
                        mapped = posixpath.normpath(posixpath.join(root_dir, t0)) if root_dir else t0
                        aliases.append((pat[:-1], mapped.rstrip('/') + '/'))
        except (ValueError, TypeError, AttributeError):
            continue
    return aliases


def _resolve_js_target(src_path: str, target: str, files: dict[str, str], graph_refs: dict, aliases: list[tuple[str, str]]) -> str | None:
    ref = graph_refs.get((src_path, 'js', target), (None, None, None))[0]
    if ref and ref in files:
        return ref
    candidate = None
    if target.startswith('.'):
        candidate = posixpath.normpath(posixpath.join(posixpath.dirname(src_path), target))
    else:
        for prefix, mapped in aliases:
            if target.startswith(prefix):
                candidate = posixpath.normpath(mapped + target[len(prefix):])
                break
    if not candidate or candidate.startswith(('/', '..')):
        return None
    choices = [candidate] + [candidate + e for e in JS_RESOLVE_EXTS] + [candidate + '/index' + e for e in JS_RESOLVE_EXTS]
    if candidate.endswith(('.js', '.mjs', '.cjs')):
        stem = candidate.rsplit('.', 1)[0]
        choices += [stem + '.ts', stem + '.tsx']
    return next((c for c in choices if c in files), None)


def _classify_py(path: str, text: str, tree: ast.AST | None, has_data_client: bool) -> dict:
    dirs = {p.lower() for p in PurePosixPath(path).parts[:-1]}
    stem = PurePosixPath(path).stem.lower()
    info = {'type': None, 'symbols': [], 'layer': 'service', 'basis': 'inferred'}
    if tree is not None:
        syms = [
            n.name
            for n in getattr(tree, 'body', [])
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        ]
        info['symbols'] = sorted(set(syms))[:24]
        has_route = any(
            isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            and any(
                isinstance(d, ast.Call)
                and isinstance(d.func, ast.Attribute)
                and d.func.attr.lower() in HTTP | {'route', 'api_route', 'websocket'}
                for d in n.decorator_list
            )
            for n in ast.walk(tree)
        )
        has_django_urls = (stem == 'urls' or 'urls' in stem) and any(
            isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'urlpatterns' for t in n.targets)
            for n in getattr(tree, 'body', [])
        )
        has_middleware = any(
            (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ('add_middleware', 'before_request', 'after_request', 'teardown_request'))
            or (isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr == 'middleware' for d in n.decorator_list))
            for n in ast.walk(tree)
        )
        has_orm = any(
            isinstance(n, ast.ClassDef)
            and (
                any(
                    (isinstance(b, ast.Name) and b.id in ('SQLModel', 'Base', 'DeclarativeBase'))
                    or (isinstance(b, ast.Attribute) and b.attr in ('Model', 'DeclarativeBase'))
                    for b in n.bases
                )
                or any(k.arg == 'table' and isinstance(k.value, ast.Constant) and k.value.value is True for k in n.keywords)
            )
            for n in ast.walk(tree)
        )
        entry = bool(re.search(r'''if\s+__name__\s*==\s*["']__main__["']|(?:FastAPI|Flask|Django)\s*\(|(?:uvicorn|gunicorn)\.run\s*\(''', text))
        config = bool(re.search(r'\b(?:BaseSettings|SettingsConfigDict|load_dotenv|os\.environ|os\.getenv)\b', text))
        if has_route or has_django_urls:
            info.update(type='route module', layer='api', basis='direct')
        elif has_middleware:
            info.update(type='middleware', layer='api', basis='direct')
        elif entry and stem in {'main', 'app', 'server', 'wsgi', 'asgi', 'manage'}:
            info.update(type='application entry point', layer='api', basis='direct')
        elif has_orm:
            info.update(type='ORM models', layer='data', basis='direct')
        elif config and stem in {'config', 'settings'}:
            info.update(type='application configuration', layer='service', basis='direct')
        elif dirs & CONTROLLER_DIRS or re.search(r'(?:controller|handler)$', stem):
            info.update(type='controller', layer='api', basis='inferred')
        elif has_data_client and (dirs & DATA_DIRS or stem in {'db', 'database', 'vectorstore', 'storage', 'repository', 'cache'}):
            info.update(type='data module', layer='data', basis='direct')
        elif dirs & DATA_DIRS:
            info.update(type='data module', layer='data', basis='inferred')
        elif dirs & SERVICE_DIRS:
            info.update(type='service module', layer='service', basis='inferred')
    return info


def _classify_js(path: str, text: str, parsed: dict, has_data_client: bool) -> dict:
    dirs = {p.lower() for p in PurePosixPath(path).parts[:-1]}
    stem = PurePosixPath(path).stem.lower()
    info = {
        'type': None,
        'symbols': parsed.get('declared_symbols', [])[:24],
        'layer': 'service',
        'basis': 'inferred',
    }
    if path.endswith('.html'):
        info.update(layer='client', basis='direct')
        return info

    is_ui = bool(parsed['has_jsx'] and (parsed['has_react'] or path.endswith(('.tsx', '.jsx'))))
    has_http = bool(parsed['http_requests'] or parsed['bases'])
    has_routes = bool(parsed['routes'])

    if has_routes:
        info.update(type='route module', layer='api', basis='direct')
    elif dirs & MIDDLEWARE_DIRS or re.search(r'(?:^|[-_.])middleware$', stem):
        info.update(type='middleware', layer='api', basis='direct' if parsed['uses'] else 'inferred')
    elif parsed['entry_hint'] and stem in {'main', 'app', 'server', 'index'}:
        info.update(type='application entry point', layer='api', basis='direct')
    elif is_ui:
        kind = 'page' if (dirs & PAGE_DIRS or re.search(r'(?:page|screen|view)$', stem)) else 'UI component'
        info.update(type=kind, layer='client', basis='direct')
    elif has_http and (dirs & (API_DIRS | FRONT_DIRS) or re.search(r'(?:^|[-_.])(?:api|client|http)(?:$|[-_.])', stem) or not (dirs & SERVICE_DIRS)):
        kind = 'API client' if (dirs & API_DIRS or re.search(r'(?:^|[-_.])(?:api|client|http)(?:$|[-_.])', stem)) else 'frontend script'
        info.update(type=kind, layer='client', basis='direct')
    elif parsed['orm_hint'] or (has_data_client and (dirs & DATA_DIRS or stem in {'db', 'database', 'prisma', 'mongoose', 'cache'})):
        info.update(type='ORM models' if parsed['orm_hint'] else 'data module', layer='data', basis='direct')
    elif parsed['config_hint'] and stem in {'config', 'settings', 'env'}:
        info.update(type='application configuration', layer='service', basis='direct')
    elif dirs & CONTROLLER_DIRS or re.search(r'(?:controller|handler)$', stem):
        info.update(type='controller', layer='api', basis='inferred')
    elif dirs & ROUTE_DIRS:
        info.update(type='route module', layer='api', basis='inferred')
    elif dirs & SERVICE_DIRS or re.search(r'(?:service|usecase|domain|business|logic)$', stem):
        info.update(type='service module', layer='service', basis='inferred')
    elif dirs & DATA_DIRS or re.search(r'(?:repository|model|schema|storage)$', stem):
        info.update(type='data module', layer='data', basis='inferred')
    elif dirs & FRONT_DIRS or path.endswith(('.tsx', '.jsx')) or parsed['has_react']:
        info.update(layer='client', basis='inferred')
    return info


def _analyze_cycles_and_disconnected(
    files: dict[str, str],
    file_edges: list[tuple[str, str, int, str]],
    nodes: list[dict],
    edges_list: list[dict],
) -> tuple[list[dict], list[dict]]:
    """Use NetworkX to detect bounded circular dependencies and disconnected components."""
    fg = nx.DiGraph()
    for p in files:
        fg.add_node(p)
    edge_evidence: dict[tuple[str, str], dict] = {}
    for src, dst, line, target in file_edges:
        if src != dst and src in files and dst in files:
            fg.add_edge(src, dst)
            edge_evidence.setdefault((src, dst), {'file': src, 'line': line, 'target': target})

    cycles: list[dict] = []
    seen_cycle_sets: set[frozenset[str]] = set()
    for scc in sorted(nx.strongly_connected_components(fg), key=lambda s: (-len(s), sorted(s)[0])):
        if len(scc) < 2:
            continue
        sub = fg.subgraph(scc)
        # One representative cycle per strongly connected group. Enumerating every
        # simple cycle can be exponential for dense or adversarial dependency graphs.
        try:
            cyc = nx.find_cycle(sub)
        except nx.NetworkXNoCycle:
            continue
        ordered = [edge[0] for edge in cyc]
        key = frozenset(ordered)
        if key not in seen_cycle_sets and len(ordered) <= 8:
            seen_cycle_sets.add(key)
            ev = [edge_evidence[(u, v)] for u, v in zip(ordered, ordered[1:] + ordered[:1]) if (u, v) in edge_evidence]
            cycles.append({
                'kind': 'file', 'nodes': ordered,
                'labels': [PurePosixPath(p).name for p in ordered],
                'length': len(ordered), 'evidence': ev[:10],
            })
        if len(cycles) >= 15:
            break

    cg = nx.DiGraph()
    cg_code = nx.DiGraph()
    node_by_id = {n['id']: n for n in nodes}
    component_evidence = {}
    code_kinds = {'imports', 'calls', 'renders', 'registers routes', 'registers middleware'}
    for n in nodes:
        cg.add_node(n['id'])
        cg_code.add_node(n['id'])
    for e in edges_list:
        if e['source'] in node_by_id and e['target'] in node_by_id:
            cg.add_edge(e['source'], e['target'])
            if e['kind'] in code_kinds:
                cg_code.add_edge(e['source'], e['target'])
                if e['evidence']:
                    item = e['evidence'][0]
                    component_evidence.setdefault((e['source'], e['target']), {'file':item['file'], 'line':item['line'], 'target':item['description']})

    for scc in sorted(nx.strongly_connected_components(cg_code), key=lambda s: (-len(s), sorted(s)[0])):
        if len(scc) < 2:
            continue
        sub = cg_code.subgraph(scc)
        try:
            cyc = nx.find_cycle(sub)
        except nx.NetworkXNoCycle:
            continue
        ordered = [edge[0] for edge in cyc]
        if len(ordered) <= 8:
            cycles.append({
                'kind': 'component', 'nodes': ordered,
                'labels': [node_by_id[nid]['label'] for nid in ordered],
                'length': len(ordered), 'evidence': [component_evidence[(u,v)] for u,v in zip(ordered,ordered[1:]+ordered[:1]) if (u,v) in component_evidence],
            })
        if len(cycles) >= 25:
            break

    disconnected: list[dict] = []
    for n in nodes:
        nid = n['id']
        if n['layer'] == 'external' or n['evidence_kind'].startswith('imported'):
            continue
        if cg.in_degree(nid) == 0 and cg.out_degree(nid) == 0:
            disconnected.append({
                'id': nid,
                'label': n['label'],
                'layer': n['layer'],
                'files': n['files'],
                'reason': 'No static incoming or outgoing connections observed within indexed files; may be a standalone entrypoint, utility script, or unused module.',
            })

    return cycles[:25], disconnected[:40]


def system_architecture(snap, graph):
    raw_files = {
        p: t
        for p, t in {**snap.files, **getattr(snap, 'architecture_files', {})}.items()
        if p.endswith(CODE) and not excluded(p)
    }
    referenced = {
        dest
        for key, (dest, _, _) in graph['refs'].items()
        if dest in raw_files and not PurePosixPath(key[0]).name.startswith('test_') and not excluded(key[0])
    }
    files = {p: t for p, t in raw_files.items() if not _is_test_only_file(p, referenced)}
    aliases = _tsconfig_aliases(snap.files)
    front: set[str] = set()
    routes: list[dict] = []
    registered: list[tuple[str, str, str, str, int]] = []
    served: list[tuple[str, int, str]] = []
    calls: list[tuple[str, str, int]] = []
    clients: list[tuple[str, tuple[str, str, str], int, str]] = []
    middleware_uses: list[tuple[str, str, int, str]] = []
    component_infos: dict[str, dict] = {}
    js_parsed: dict[str, dict] = {}
    js_bindings_by_path: dict[str, list[tuple[str | None, str | None, str, int, bool]]] = {}
    unresolved_dependencies: list[dict] = []
    seen_unresolved: set[tuple[str, int, str]] = set()
    js_use_refs: list[tuple[str, str, str, str, int]] = []
    file_edges: list[tuple[str, str, int, str]] = []

    py_files = [p for p in files if p.endswith(('.py', '.pyi'))]
    py_roots = {
        PurePosixPath(p).parts[0]
        for p in py_files
        if len(PurePosixPath(p).parts) > 1
    } | {
        PurePosixPath(p).stem
        for p in py_files
        if len(PurePosixPath(p).parts) == 1
    }
    py_roots -= {'src', 'lib'}
    for p in py_files:
        parts = PurePosixPath(p).parts
        if len(parts) > 2 and parts[0] in ('src', 'lib'):
            py_roots.add(parts[1])

    def add_unresolved(file_path: str, line: int, target: str, language: str, reason: str):
        key = (file_path, line, target)
        if key in seen_unresolved or len(unresolved_dependencies) >= 120:
            return
        seen_unresolved.add(key)
        unresolved_dependencies.append({
            'file': file_path,
            'line': line,
            'target': target[:180],
            'language': language,
            'status': 'unknown',
            'reason': reason,
        })

    # Pass 1: parse files, extract clients, routes, imports, and unresolved dependencies
    for p, t in sorted(files.items()):
        if not p.endswith(('.py', '.pyi')):
            if p.endswith('.html'):
                component_infos[p] = _classify_js(p, t, {}, False)
                front.add(p)
                for src in SCRIPT.findall(t):
                    if src.startswith(('http:', 'https:', '//')):
                        continue
                    dest = posixpath.normpath(posixpath.join(posixpath.dirname(p), src.lstrip('/')))
                    if dest in files:
                        front.add(dest)
                        file_edges.append((p, dest, t.count('\n', 0, t.find(src)) + 1, src))
                continue

            parsed = extract_js_module(p, t)
            js_parsed[p] = parsed
            has_data_client = False
            bindings: list[tuple[str | None, str | None, str, int, bool]] = []
            seen_pkg_line: set[tuple[str, int]] = set()
            for imp in parsed['imports']:
                target = imp['target']
                line = imp['line']
                for package, client in JS_CLIENTS.items():
                    if target == package or target.startswith(package + '/'):
                        if (package, line) not in seen_pkg_line:
                            seen_pkg_line.add((package, line))
                            clients.append((p, client, line, 'direct'))
                        if client[2] == 'data':
                            has_data_client = True
                        break
                is_local_ref = target.startswith('.') or any(target.startswith(pref) for pref, _ in aliases)
                if is_local_ref:
                    dest = _resolve_js_target(p, target, files, graph['refs'], aliases)
                    if dest and dest in files:
                        bindings.append((imp['local'], imp['imported'], dest, line, imp['is_type']))
                        file_edges.append((p, dest, line, target))
                    elif not target.lower().endswith(ASSET_EXTS):
                        add_unresolved(p, line, target, 'js', 'Relative or aliased JS/TS import did not resolve within indexed source.')

            js_bindings_by_path[p] = bindings
            info = _classify_js(p, t, parsed, has_data_client)
            component_infos[p] = info

            dirs = {part.lower() for part in PurePosixPath(p).parts[:-1]}
            if (
                info['layer'] == 'client'
                or p.endswith(('.tsx', '.jsx'))
                or bool(dirs & FRONT_DIRS)
                or (parsed['http_requests'] and not parsed['routes'] and not parsed['entry_hint'])
            ):
                front.add(p)

            imports_by_local = {local: dest for local, _, dest, _, _ in bindings if local}
            for r in parsed['routes']:
                rpath = route(r['path'])
                if not rpath:
                    continue
                h_calls = []
                for root_ident, full_sym, cline in r['handler_calls_raw']:
                    if root_ident in imports_by_local:
                        h_calls.append({
                            'target_file': imports_by_local[root_ident],
                            'symbol': full_sym,
                            'line': cline,
                        })
                h_calls.sort(key=lambda x: (x['line'], x['target_file']))
                routes.append({
                    'file': p,
                    'line': r['line'],
                    'method': r['method'],
                    'path': rpath,
                    'router': r['router'],
                    'handler': r['handler'],
                    'handler_calls': h_calls[:20],
                })

            for u in parsed['uses']:
                for ident, uline in u['idents']:
                    if ident in imports_by_local:
                        js_use_refs.append((p, imports_by_local[ident], ident, u['prefix'], uline))

            for sm_line, sm_desc in parsed['static_mounts']:
                served.append((p, sm_line, sm_desc))
            continue

        # Python AST analysis
        try:
            tree = ast.parse(t)
        except (SyntaxError, ValueError, RecursionError):
            component_infos[p] = _classify_py(p, t, None, False)
            continue

        imports: dict[str, tuple[str, str]] = {}
        prefixes: dict[str, str] = {}
        has_data_client = False
        module_name = p.removesuffix('.pyi').removesuffix('.py').replace('/', '.')
        if module_name.endswith('.__init__'):
            module_name = module_name[:-9]
        module_name = module_name.removeprefix('src.')
        pkg_name = module_name if p.endswith(('/__init__.py', '/__init__.pyi')) else module_name.rpartition('.')[0]

        for n in ast.walk(tree):
            names: list[str] = []
            if isinstance(n, ast.Import):
                for a in n.names:
                    names.append(a.name)
                    dest = graph['refs'].get((p, 'py', a.name, None), (None, None, None))[0]
                    if dest in files:
                        imports[a.asname or a.name] = (dest, a.name)
                        file_edges.append((p, dest, n.lineno, a.name))
                    else:
                        top = a.name.split('.')[0]
                        if top in py_roots and top not in sys.stdlib_module_names:
                            add_unresolved(p, n.lineno, a.name, 'py', 'Local Python package import did not resolve within indexed source.')
            elif isinstance(n, ast.ImportFrom):
                base = n.module or ''
                resolved_base = base
                out_of_bounds = False
                if n.level:
                    parts = pkg_name.split('.') if pkg_name else []
                    if n.level > len(parts):
                        out_of_bounds = True
                    else:
                        prefix = '.'.join(parts[:len(parts) - n.level + 1])
                        resolved_base = '.'.join(x for x in (prefix, base) if x)
                if resolved_base:
                    names = [resolved_base]
                for a in n.names:
                    if a.name == '*':
                        continue
                    if out_of_bounds:
                        add_unresolved(p, n.lineno, ('.' * n.level) + base + '.' + a.name, 'py', 'Relative Python import exceeds package depth.')
                        continue
                    dest = graph['refs'].get((p, 'py', resolved_base, a.name), (None, None, None))[0]
                    if dest in files:
                        imports[a.asname or a.name] = (dest, a.name)
                        file_edges.append((p, dest, n.lineno, f'{resolved_base}.{a.name}' if resolved_base else a.name))
                    else:
                        top = resolved_base.split('.')[0] if resolved_base else ''
                        if n.level > 0 or (top in py_roots and top not in sys.stdlib_module_names):
                            target_label = f"{'.' * n.level}{base}.{a.name}" if n.level else f'{resolved_base}.{a.name}'
                            add_unresolved(p, n.lineno, target_label, 'py', 'Local Python import did not resolve within indexed source.')
            for name in names:
                for prefix, info in CLIENTS.items():
                    if name == prefix or name.startswith(prefix + '.'):
                        clients.append((p, info, n.lineno, 'direct'))
                        if info[2] == 'data':
                            has_data_client = True
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call):
                f = n.value.func
                fname = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ''
                if fname in ('APIRouter', 'Blueprint'):
                    for target in n.targets:
                        if isinstance(target, ast.Name):
                            prefixes[target.id] = kw(n.value, 'prefix') or kw(n.value, 'url_prefix') or ''

        # Literal HTTP endpoint hints in Python (e.g. OLLAMA_URL defaulting to localhost:11434)
        for m in re.finditer(r'["\x27](https?://(?:localhost|127\.0\.0\.1):11434[^"\x27]*)["\x27]', t):
            clients.append((p, ('ollama', 'Ollama model client', 'external'), t.count('\n', 0, m.start()) + 1, 'inferred'))

        component_infos[p] = _classify_py(p, t, tree, has_data_client)
        if _is_trivial_init(p, tree):
            component_infos[p]['trivial_init'] = True

        for n in ast.walk(tree):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for d in n.decorator_list:
                    if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and isinstance(d.func.value, ast.Name) and d.args:
                        method = d.func.attr.lower()
                        path = literal(d.args[0])
                        if path is not None and (method in HTTP or method in ('route', 'api_route', 'websocket')):
                            path = join(prefixes.get(d.func.value.id, ''), path)
                            if path:
                                handler_calls = []
                                for call in ast.walk(n):
                                    if not isinstance(call, ast.Call):
                                        continue
                                    dotted = _dotted(call.func)
                                    if not dotted:
                                        continue
                                    ident = next((cand for cand in (dotted, dotted.rpartition('.')[0], dotted.split('.')[0]) if cand in imports), None)
                                    if ident:
                                        handler_calls.append({
                                            'target_file': imports[ident][0],
                                            'symbol': dotted,
                                            'line': call.lineno,
                                        })
                                handler_calls.sort(key=lambda x: (x['line'], x['target_file']))
                                routes.append({
                                    'file': p,
                                    'line': n.lineno,
                                    'method': 'WS' if method == 'websocket' else ('ANY' if method in ('route', 'api_route') else method.upper()),
                                    'path': path,
                                    'router': d.func.value.id,
                                    'handler': n.name,
                                    'handler_calls': handler_calls[:20],
                                })
            if not isinstance(n, ast.Call):
                continue
            f = n.func
            if isinstance(f, ast.Attribute) and f.attr in ('include_router', 'register_blueprint') and n.args and isinstance(n.args[0], ast.Name):
                target = imports.get(n.args[0].id)
                if target:
                    registered.append((p, *target, kw(n, 'prefix') or kw(n, 'url_prefix') or '', n.lineno))
            if isinstance(f, ast.Attribute) and f.attr == 'add_middleware' and n.args and isinstance(n.args[0], ast.Name):
                target = imports.get(n.args[0].id)
                if target:
                    middleware_uses.append((p, target[0], n.lineno, 'Literal add_middleware registration'))
            if isinstance(f, ast.Attribute) and f.attr == 'mount' and n.args and literal(n.args[0]) is not None:
                served.append((p, n.lineno, 'Literal static mount'))
            dotted = _dotted(f)
            if dotted:
                ident = next((cand for cand in (dotted, dotted.rpartition('.')[0], dotted.split('.')[0]) if cand in imports), None)
                if ident:
                    calls.append((p, imports[ident][0], n.lineno))

    for p, dest, local, prefix, line in js_use_refs:
        target_type = component_infos.get(dest, {}).get('type')
        if target_type == 'middleware':
            middleware_uses.append((p, dest, line, 'Literal app.use registration' + (' at ' + prefix if prefix else '')))
        elif target_type == 'route module':
            registered.append((p, dest, local, prefix, line))

    # Route registration prefixes are literal, not guessed. Nested dynamic mounts are outside scope.
    expanded = []
    for r in routes[:MAX_ROUTES]:
        contexts = [
            (host, pre, line)
            for host, dest, name, pre, line in registered
            if dest == r['file'] and (name == r['router'] or not r['file'].endswith(('.py', '.pyi')))
        ] or [(None, '', None)]
        for host, pre, line in contexts:
            path = join(pre, r['path'])
            if path:
                expanded.append({**r, 'path': path, 'registered_by': host, 'registration_line': line})
    routes = expanded

    api = {r['file'] for r in routes} | {p for p, *_ in registered} | {p for p, *_ in served} | {p for p, *_ in middleware_uses}

    # A module called by an API route/entry handler is strong source evidence for an application service.
    for p, d, _ in calls:
        if (p in api or component_infos.get(p, {}).get('layer') == 'api') and d in component_infos and component_infos[d].get('type') is None:
            if component_infos[d].get('layer') != 'data':
                component_infos[d].update(type='service module', layer='service', basis='direct')

    involved = api | front | {p for p, _, _, _ in clients} | set(files.keys())
    groups = defaultdict(list)
    for p in sorted(involved):
        if p not in files:
            continue
        info = component_infos.get(p, {})
        if info.get('trivial_init'):
            continue
        parts = PurePosixPath(p).parts
        layer = 'client' if p in front and p not in api else 'api' if p in api else info.get('layer') or 'service'
        component_type = info.get('type')
        if component_type and layer != 'client':
            key = p
        elif component_type and p.endswith(('.tsx', '.jsx')):
            key = p
        elif layer == 'client':
            key = parts[0] if len(parts) > 1 else 'root'
        elif len(parts) > 2:
            key = str(PurePosixPath(p).parent)
        else:
            key = p
        groups[layer, key].append(p)

    nodes: list[dict] = []
    owner: dict[str, str] = {}
    edges: dict[tuple[str, str, str], dict] = {}
    unresolved_by_file: dict[str, list[dict]] = defaultdict(list)
    for u in unresolved_dependencies:
        unresolved_by_file[u['file']].append(u)

    for layer, _ in LAYERS:
        entries = sorted([(k, ps) for (lyr, k), ps in groups.items() if lyr == layer], key=lambda x: (-len(x[1]), x[0]))
        if len(entries) > 24:
            entries = entries[:23] + [('Additional ' + layer + ' modules', [p for _, ps in entries[23:] for p in ps])]
        for k, ps in entries:
            info = component_infos.get(ps[0], {})
            component_type = info.get('type')
            ident = 'component-' + hashlib.sha1((layer + ':' + k).encode()).hexdigest()[:12]
            rr = [r for r in routes if r['file'] in ps]
            if component_type:
                name = component_type.title() + ' · ' + title(ps[0])
            elif layer == 'client' and len(entries) == 1:
                name = 'Web interface'
            elif layer == 'client':
                name = 'Frontend · ' + k
            elif layer == 'api' and any(p in {a for a, *_ in registered} | {a for a, *_ in served} for p in ps):
                name = 'API entry · ' + PurePosixPath(ps[0]).name
            elif layer == 'api' and len(ps) > 1:
                name = 'API routes · ' + k
            else:
                name = title(ps[0]) if len(ps) == 1 else k

            detail = f'{len(rr)} declared routes' if rr else f'{len(ps)} source files' if len(ps) > 1 else '1 source file'
            syms = info.get('symbols', [])
            if component_type and syms:
                detail += f' · {len(syms)} symbols'
            node_unknowns = [u for p in ps for u in unresolved_by_file.get(p, [])]
            if node_unknowns:
                detail += f' · {len(node_unknowns)} unknown'
            evidence_kind = ('source-declared ' if info.get('basis') == 'direct' else 'path-inferred ') + component_type if component_type else 'source group'
            nodes.append({
                'id': ident,
                'label': name,
                'layer': layer,
                'detail': detail,
                'files': ps[:30],
                'file_count': len(ps),
                'evidence_kind': evidence_kind,
                'component_type': component_type,
                'basis': info.get('basis', 'inferred'),
                'symbols': syms[:20],
                'routes': rr[:25],
                'unknown_dependencies': node_unknowns[:20],
            })
            owner.update({p: ident for p in ps})

    def add_edge(a, b, kind, file_path, line, description, basis='direct'):
        if not a or not b or a == b:
            return
        key = (a, b, kind)
        if key not in edges and len(edges) >= 1200:
            return
        e = edges.setdefault(key, {'source': a, 'target': b, 'kind': kind, 'basis': basis, 'count': 0, 'evidence': []})
        if basis == 'direct':
            e['basis'] = 'direct'
        e['count'] += 1
        item = {'file': file_path, 'line': line, 'description': description}
        if len(e['evidence']) < 16 and item not in e['evidence']:
            e['evidence'].append(item)

    # JS/TS symbol calls & JSX component renders
    for p, bindings in js_bindings_by_path.items():
        parsed = js_parsed.get(p, {})
        by_local = {local: dest for local, _, dest, _, is_type in bindings if local and not is_type}
        for tag, line in parsed.get('jsx_tags', []):
            dest = by_local.get(tag)
            if dest and dest in files:
                add_edge(owner.get(p), owner.get(dest), 'renders', p, line, f'JSX renders <{tag} /> from {dest}', 'direct')
        for root_ident, full_sym, line in parsed.get('calls', []):
            dest = by_local.get(root_ident)
            if dest and dest in files:
                calls.append((p, dest, line))
        # Direct local imports (including side-effect / type-only imports)
        for _, _, dest, line, _ in bindings:
            if dest in files:
                add_edge(owner.get(p), owner.get(dest), 'imports', p, line, 'Resolved local import of ' + dest, 'direct')

    called_pairs = {(p, d) for p, d, _ in calls}
    for key, (dest, line, _) in list(graph['refs'].items())[:6000]:
        p = key[0]
        if dest and dest in files and (p, dest) not in called_pairs:
            add_edge(owner.get(p), owner.get(dest), 'imports', p, line, 'Resolved local import of ' + str(dest), 'direct')
    for p, d, line in calls:
        add_edge(owner.get(p), owner.get(d), 'calls', p, line, 'Call through imported symbol from ' + d, 'direct')
    for p, d, _, _, line in registered:
        add_edge(owner.get(p), owner.get(d), 'registers routes', p, line, 'Literal router registration', 'direct')
    for p, d, line, description in middleware_uses:
        add_edge(owner.get(p), owner.get(d), 'registers middleware', p, line, description, 'direct')

    # Frontend HTTP requests matched against declared literal backend routes
    requests: list[dict] = []
    unmatched: list[dict] = []
    for p in sorted(front):
        if p not in owner or p.endswith('.html'):
            continue
        parsed = js_parsed.get(p)
        if not parsed:
            continue
        for req in parsed['http_requests'][:MAX_HTTP_REQUESTS]:
            raw = req['raw_url']
            line = req['line']
            method = req['method']
            path = route(raw)
            if not path:
                continue
            try:
                host = urlsplit(raw).hostname
            except ValueError:
                continue
            if host and host not in ('localhost', '127.0.0.1', '::1'):
                continue
            scored = []
            for r in routes:
                if r['method'] not in (method, 'ANY'):
                    continue
                sc = _match_score(path, r['path'])
                if sc is not None:
                    scored.append((sc, r))
            if scored:
                best = min(sc for sc, _ in scored)
                cand = [r for sc, r in scored if sc == best]
            else:
                cand = []
            if len(cand) == 1:
                r = cand[0]
                add_edge(owner[p], owner.get(r['file']), 'HTTP', p, line, f"{r['method']} {r['path']} → {r['file']}:{r['line']}", 'direct')
                requests.append({
                    'file': p,
                    'line': line,
                    'method': r['method'],
                    'path': r['path'],
                    'target_file': r['file'],
                    'target_line': r['line'],
                    'handler': r['handler'],
                    'handler_calls': r['handler_calls'],
                })
            else:
                unmatched.append({
                    'file': p,
                    'line': line,
                    'method': method,
                    'path': path,
                    'reason': 'No unique matching literal route',
                })

    frontend = [n for n in nodes if n['layer'] == 'client']
    if len(frontend) == 1:
        for p, line, kind in served:
            add_edge(owner.get(p), frontend[0]['id'], 'serves assets', p, line, kind + '; sole frontend group is an inferred association', 'inferred')

    existing = {n['id'] for n in nodes}
    for p, (ident, name, layer), line, basis in clients:
        if p not in owner:
            continue
        target = 'integration:' + ident
        if target not in existing:
            nodes.append({
                'id': target,
                'label': name,
                'layer': layer,
                'detail': 'Referenced library/client' if basis == 'direct' else 'Referenced service URL',
                'files': [],
                'file_count': 0,
                'evidence_kind': 'imported integration; runtime unverified' if basis == 'direct' else 'inferred integration from URL constant; runtime unverified',
                'component_type': 'integration',
                'basis': basis,
                'symbols': [],
                'routes': [],
                'unknown_dependencies': [],
            })
            existing.add(target)
        desc = ('Import evidence for ' if basis == 'direct' else 'Configured service URL hint for ') + name
        add_edge(owner[p], target, 'uses client', p, line, desc, basis)

    layer_order = [k for k, _ in LAYERS]
    nodes.sort(key=lambda n: (layer_order.index(n['layer']), n['label']))
    es = sorted(edges.values(), key=lambda e: (e['kind'] != 'HTTP', e['kind'] != 'calls', e['kind'] == 'imports', e['source'], e['target']))
    # The repository snapshot already enforces file and byte budgets; cap graph
    # traversal inputs as an additional guard against import-heavy source.
    file_edges = file_edges[:MAX_FILE_EDGES]
    cycles, disconnected = _analyze_cycles_and_disconnected(files, file_edges, nodes, es)

    summary: list[str] = []
    if frontend:
        summary.append(f'The code contains {len(frontend)} presentation component(s).')
    if requests:
        summary.append(f'{len(requests)} frontend HTTP requests match declared backend endpoints, including literal router prefixes.')
        first = next((r for r in requests if r['handler_calls']), requests[0])
        sentence = f"For example, the frontend sends {first['method']} {first['path']} to the {first['handler']} handler in {first['target_file']}."
        if first['handler_calls']:
            names = list(dict.fromkeys(c['symbol'] for c in first['handler_calls']))[:4]
            sentence += ' The handler contains calls to ' + ', '.join(names) + '.'
        summary.append(sentence)
    elif frontend and api:
        summary.append('Frontend and API candidates are present, but no unique literal HTTP link was established.')
    if routes:
        summary.append(f'{len(routes)} route declarations were found in application source.')
    if calls:
        summary.append(f'{len(calls)} calls through imported application symbols were detected.')
    if cycles:
        summary.append(f'{len(cycles)} circular dependency cycle(s) were detected.')
    if unresolved_dependencies:
        summary.append(f'{len(unresolved_dependencies)} unresolved local dependency reference(s) are marked unknown.')
    integrations = [n['label'] for n in nodes if n['layer'] == 'external' or n['evidence_kind'].startswith(('imported', 'inferred integration'))]
    if integrations:
        summary.append('Referenced integrations: ' + ', '.join(integrations) + '. Imports do not confirm deployed or running services.')

    return {
        'version': 2,
        'layers': [{'id': k, 'label': v} for k, v in LAYERS if any(n['layer'] == k for n in nodes)],
        'nodes': nodes,
        'edges': es[:160],
        'edge_count': len(es),
        'requests': requests[:100],
        'unmatched_requests': unmatched[:100],
        'routes': routes[:120],
        'unresolved_dependencies': unresolved_dependencies[:100],
        'circular_dependencies': cycles,
        'disconnected_components': disconnected,
        'analysis': {
            'parsers': {'python': 'ast', 'js_ts': 'tree-sitter' if TREE_SITTER_AVAILABLE else 'regex'},
            'graph_engine': 'networkx',
            'file_nodes': len(files),
            'file_edges': len(file_edges),
            'cycle_count': len(cycles),
            'unknown_count': len(unresolved_dependencies),
            'disconnected_count': len(disconnected),
        },
        'summary': ' '.join(summary) or 'Not enough indexed source evidence to infer a layered application.',
        'method': 'Static inference from Python AST, Tree-sitter JS/TS AST, NetworkX dependency graph analysis, literal HTTP requests, router registrations and integration imports. Not runtime tracing.',
        'extra_html_files': len(getattr(snap, 'architecture_files', {})),
    }
