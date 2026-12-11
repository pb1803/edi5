"""Syntax-aware JS/TS extraction using tree-sitter with regex fallback."""
from __future__ import annotations

from threading import local
import re

try:
    import tree_sitter
    import tree_sitter_javascript as _ts_js
    import tree_sitter_typescript as _ts_ts
    TREE_SITTER_AVAILABLE = True
except ImportError:  # pragma: no cover - optional fallback path
    TREE_SITTER_AVAILABLE = False

HTTP_METHODS = {'get', 'post', 'put', 'patch', 'delete', 'options', 'head', 'all'}
CLIENT_CALL_METHODS = {'get', 'post', 'put', 'patch', 'delete'}


_parsers = local()


def _parser(kind: str):
    if not TREE_SITTER_AVAILABLE:
        return None
    cache = getattr(_parsers, 'cache', None)
    if cache is None:
        cache = _parsers.cache = {}
    if kind in cache:
        return cache[kind]
    if kind == 'ts':
        lang = tree_sitter.Language(_ts_ts.language_typescript())
    elif kind == 'tsx':
        lang = tree_sitter.Language(_ts_ts.language_tsx())
    else:
        lang = tree_sitter.Language(_ts_js.language())
    cache[kind] = tree_sitter.Parser(lang)
    return cache[kind]


def _node_text(node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode('utf-8', 'replace')


def _unquote(node, src: bytes) -> str | None:
    if node is None:
        return None
    if node.type == 'string':
        raw = _node_text(node, src)
        if len(raw) >= 2 and raw[0] in ('"', "'") and raw[-1] == raw[0]:
            return raw[1:-1]
    if node.type == 'template_string':
        # Only pure literal template string without substitutions
        if all(c.type in ('`', 'string_fragment') for c in node.children):
            return ''.join(_node_text(c, src) for c in node.children if c.type == 'string_fragment')
    return None


def _walk(node):
    stack = [node]
    while stack:
        cur = stack.pop()
        yield cur
        for child in reversed(cur.children):
            stack.append(child)


def _extract_bases_ts(root, src: bytes) -> dict[str, str]:
    """Extract literal base URL bindings and axios/createClient baseURL options."""
    bases: dict[str, str] = {}
    base_name = re.compile(r'^(?:this\.)?[A-Za-z_$][\w$]*(?:BASE(?:_URL)?|URL|ENDPOINT)$', re.I)
    for node in _walk(root):
        if node.type == 'assignment_expression':
            left = node.child_by_field_name('left')
            right = node.child_by_field_name('right')
            val = _unquote(right, src)
            if left is not None and val is not None:
                lname = _node_text(left, src)
                if base_name.match(lname):
                    bases[lname] = val
        elif node.type == 'variable_declarator':
            name_node = node.child_by_field_name('name')
            val_node = node.child_by_field_name('value')
            if name_node is None or val_node is None:
                continue
            vname = _node_text(name_node, src)
            lit = _unquote(val_node, src)
            if lit is not None and base_name.match(vname):
                bases[vname] = lit
            elif val_node.type == 'call_expression':
                fn = val_node.child_by_field_name('function')
                args = val_node.child_by_field_name('arguments')
                fn_text = _node_text(fn, src) if fn else ''
                if fn_text in ('axios.create', 'createClient') and args is not None:
                    for arg in args.named_children:
                        if arg.type != 'object':
                            continue
                        for pair in arg.named_children:
                            if pair.type != 'pair':
                                continue
                            k = pair.child_by_field_name('key')
                            v = pair.child_by_field_name('value')
                            if k and _node_text(k, src) in ('baseURL', 'baseUrl') and (u := _unquote(v, src)):
                                bases[vname] = u
    return bases


def _resolve_template_expr(expr_node, src: bytes, bases: dict[str, str]) -> str | None:
    """Resolve safe static base expressions including simple .replace('a', 'b')."""
    if expr_node is None:
        return None
    raw = _node_text(expr_node, src).strip()
    if raw in bases:
        return bases[raw]
    if expr_node.type == 'call_expression':
        fn = expr_node.child_by_field_name('function')
        args = expr_node.child_by_field_name('arguments')
        if fn and fn.type == 'member_expression' and args is not None:
            prop = fn.child_by_field_name('property')
            obj = fn.child_by_field_name('object')
            if prop and obj and _node_text(prop, src) == 'replace':
                obj_name = _node_text(obj, src).strip()
                named_args = [c for c in args.named_children]
                if obj_name in bases and len(named_args) == 2:
                    a0 = _unquote(named_args[0], src)
                    a1 = _unquote(named_args[1], src)
                    if a0 is not None and a1 is not None:
                        return bases[obj_name].replace(a0, a1, 1)
    if re.fullmatch(r'(?:this\.)?[\w$.]+', raw):
        return '{param}'
    return None


def _resolve_url_node(node, src: bytes, bases: dict[str, str]) -> str | None:
    if node is None:
        return None
    lit = _unquote(node, src)
    if lit is not None:
        return lit
    if node.type == 'template_string':
        parts: list[str] = []
        for child in node.children:
            if child.type == 'string_fragment':
                parts.append(_node_text(child, src))
            elif child.type == 'template_substitution':
                inner = next((c for c in child.named_children), None)
                resolved = _resolve_template_expr(inner, src, bases)
                if resolved is None:
                    return None
                parts.append(resolved)
        joined = ''.join(parts)
        return None if joined.startswith('{param}') else joined
    if node.type == 'binary_expression':
        op = next((c for c in node.children if not c.is_named), None)
        if op and _node_text(op, src) == '+':
            left = _resolve_url_node(node.child_by_field_name('left'), src, bases)
            right = _resolve_url_node(node.child_by_field_name('right'), src, bases)
            if left is not None and right is not None:
                return left + right
    return None


def _calls_in_subtree(node, src: bytes) -> list[tuple[str, str, int]]:
    found: list[tuple[str, str, int]] = []
    for sub in _walk(node):
        if sub.type != 'call_expression':
            continue
        fn = sub.child_by_field_name('function')
        if fn is None:
            continue
        line = sub.start_point[0] + 1
        if fn.type == 'identifier':
            name = _node_text(fn, src)
            found.append((name, name, line))
        elif fn.type == 'member_expression':
            obj = fn.child_by_field_name('object')
            prop = fn.child_by_field_name('property')
            if obj and prop and obj.type == 'identifier':
                root_name = _node_text(obj, src)
                found.append((root_name, f'{root_name}.{_node_text(prop, src)}', line))
    return found


def _extract_with_treesitter(path: str, text: str) -> dict | None:
    ext = path.rsplit('.', 1)[-1].lower() if '.' in path else 'js'
    kind = 'tsx' if ext == 'tsx' else 'ts' if ext == 'ts' else 'js'
    parser = _parser(kind)
    if parser is None:
        return None
    src = text.encode('utf-8', 'replace')
    tree = parser.parse(src)
    root = tree.root_node

    imports: list[dict] = []
    declared_symbols: set[str] = set()
    jsx_tags: list[tuple[str, int]] = []
    has_jsx = False
    has_react = False
    calls: list[tuple[str, str, int]] = []
    http_requests: list[dict] = []
    routes: list[dict] = []
    uses: list[dict] = []
    static_mounts: list[tuple[int, str]] = []
    entry_hint = False
    config_hint = False
    orm_hint = False

    bases = _extract_bases_ts(root, src)

    def add_import(target: str, imported: str | None, local: str | None, line: int, is_type: bool = False):
        if not target:
            return
        imports.append({'target': target, 'imported': imported, 'local': local, 'line': line, 'is_type': is_type})
        if target in ('react', 'react-dom', 'react-router', 'react-router-dom', 'next'):
            nonlocal has_react
            has_react = True

    for node in _walk(root):
        ntype = node.type
        line = node.start_point[0] + 1

        if ntype in ('import_statement', 'export_statement'):
            source_node = node.child_by_field_name('source')
            target = _unquote(source_node, src)
            if target:
                is_type = any(_node_text(c, src) == 'type' for c in node.children if not c.is_named)
                clause = next((c for c in node.children if c.type in ('import_clause', 'export_clause')), None)
                if clause is None:
                    add_import(target, None, None, line, is_type)
                else:
                    matched_any = False
                    for child in clause.named_children:
                        if child.type == 'identifier':
                            add_import(target, 'default', _node_text(child, src), line, is_type)
                            matched_any = True
                        elif child.type == 'namespace_import':
                            ident = next((c for c in child.named_children if c.type == 'identifier'), None)
                            if ident:
                                add_import(target, '*', _node_text(ident, src), line, is_type)
                                matched_any = True
                        elif child.type in ('named_imports', 'named_exports'):
                            for spec in child.named_children:
                                if spec.type in ('import_specifier', 'export_specifier'):
                                    name_n = spec.child_by_field_name('name')
                                    alias_n = spec.child_by_field_name('alias')
                                    if name_n:
                                        imp_name = _node_text(name_n, src)
                                        loc_name = _node_text(alias_n, src) if alias_n else imp_name
                                        add_import(target, imp_name, loc_name, line, is_type)
                                        matched_any = True
                        elif child.type == 'export_specifier':
                            name_n = child.child_by_field_name('name')
                            alias_n = child.child_by_field_name('alias')
                            if name_n:
                                imp_name = _node_text(name_n, src)
                                loc_name = _node_text(alias_n, src) if alias_n else imp_name
                                add_import(target, imp_name, loc_name, line, is_type)
                                matched_any = True
                    if not matched_any:
                        add_import(target, '*', None, line, is_type)

        elif ntype == 'variable_declarator':
            name_node = node.child_by_field_name('name')
            val_node = node.child_by_field_name('value')
            if name_node and val_node:
                if val_node.type == 'call_expression':
                    fn = val_node.child_by_field_name('function')
                    args = val_node.child_by_field_name('arguments')
                    if fn and _node_text(fn, src) == 'require' and args:
                        first = next((c for c in args.named_children), None)
                        target = _unquote(first, src)
                        if target:
                            if name_node.type == 'identifier':
                                add_import(target, 'default', _node_text(name_node, src), line)
                            elif name_node.type == 'object_pattern':
                                for prop in name_node.named_children:
                                    if prop.type == 'shorthand_property_identifier_pattern':
                                        nm = _node_text(prop, src)
                                        add_import(target, nm, nm, line)
                                    elif prop.type == 'pair_pattern':
                                        k = prop.child_by_field_name('key')
                                        v = prop.child_by_field_name('value')
                                        if k and v and v.type == 'identifier':
                                            add_import(target, _node_text(k, src), _node_text(v, src), line)
                if name_node.type == 'identifier' and val_node.type in ('arrow_function', 'function_expression', 'function'):
                    sym = _node_text(name_node, src)
                    if sym and sym[0].isupper():
                        declared_symbols.add(sym)
                    elif sym:
                        declared_symbols.add(sym)

        elif ntype in ('function_declaration', 'class_declaration'):
            name_node = node.child_by_field_name('name')
            if name_node:
                declared_symbols.add(_node_text(name_node, src))

        elif ntype in ('jsx_opening_element', 'jsx_self_closing_element'):
            has_jsx = True
            name_node = node.child_by_field_name('name')
            if name_node:
                tag = _node_text(name_node, src)
                base_tag = tag.split('.', 1)[0]
                if base_tag and base_tag[0].isupper():
                    jsx_tags.append((base_tag, line))

        elif ntype == 'member_expression':
            txt = _node_text(node, src)
            if txt == 'process.env' or txt == 'import.meta.env':
                config_hint = True

        elif ntype == 'new_expression':
            ctor = node.child_by_field_name('constructor')
            if ctor:
                cname = _node_text(ctor, src)
                if cname in ('Schema', 'mongoose.Schema', 'PrismaClient', 'DataSource'):
                    orm_hint = True
                if cname == 'Hono':
                    entry_hint = True

        elif ntype == 'call_expression':
            fn = node.child_by_field_name('function')
            args = node.child_by_field_name('arguments')
            if fn is None:
                continue
            fn_text = _node_text(fn, src)
            if fn.type == 'identifier':
                calls.append((fn_text, fn_text, line))
                if fn_text == 'import' and args:
                    first = next((c for c in args.named_children), None)
                    target = _unquote(first, src)
                    if target:
                        add_import(target, None, None, line)
                elif fn_text in ('express', 'fastify', 'createServer', 'createRoot', 'hydrateRoot'):
                    if fn_text in ('createRoot', 'hydrateRoot'):
                        has_react = True
                    else:
                        entry_hint = True
            elif fn.type == 'member_expression':
                obj = fn.child_by_field_name('object')
                prop = fn.child_by_field_name('property')
                if obj and prop:
                    obj_name = _node_text(obj, src)
                    prop_name = _node_text(prop, src)
                    if obj.type == 'identifier':
                        calls.append((obj_name, f'{obj_name}.{prop_name}', line))
                    if fn_text == 'React.createElement':
                        has_react = True
                    if fn_text == 'dotenv.config':
                        config_hint = True
                    if fn_text in ('mongoose.model', 'sequelize.define'):
                        orm_hint = True
                    if fn_text in ('express.static', 'serveStatic'):
                        static_mounts.append((line, 'Literal static middleware mount'))
                    if prop_name == 'listen' and obj_name in ('app', 'server', 'fastify', 'httpServer'):
                        entry_hint = True
                    if prop_name == 'use' and obj.type == 'identifier' and args is not None:
                        named = [c for c in args.named_children]
                        prefix = ''
                        arg_start = 0
                        if named and (p_str := _unquote(named[0], src)) is not None:
                            prefix = p_str
                            arg_start = 1
                        arg_idents: list[tuple[str, int]] = []
                        for a in named[arg_start:]:
                            if a.type == 'identifier':
                                arg_idents.append((_node_text(a, src), a.start_point[0] + 1))
                            elif a.type == 'call_expression':
                                for sub_root, _, sub_line in _calls_in_subtree(a, src):
                                    arg_idents.append((sub_root, sub_line))
                        if arg_idents:
                            uses.append({'router': obj_name, 'prefix': prefix, 'idents': arg_idents, 'line': line})

                    # Route registration: router.get('/path', ...handlers)
                    if prop_name.lower() in HTTP_METHODS and obj.type == 'identifier' and args is not None:
                        named = [c for c in args.named_children]
                        if named:
                            rpath = _unquote(named[0], src)
                            if rpath is not None and rpath.startswith('/'):
                                h_calls: list[tuple[str, str, int]] = []
                                h_names: list[str] = []
                                for h in named[1:]:
                                    if h.type == 'identifier':
                                        nm = _node_text(h, src)
                                        h_names.append(nm)
                                        h_calls.append((nm, nm, h.start_point[0] + 1))
                                    elif h.type == 'member_expression':
                                        h_obj = h.child_by_field_name('object')
                                        h_prop = h.child_by_field_name('property')
                                        if h_obj and h_prop and h_obj.type == 'identifier':
                                            nm = f'{_node_text(h_obj, src)}.{_node_text(h_prop, src)}'
                                            h_names.append(nm)
                                            h_calls.append((_node_text(h_obj, src), nm, h.start_point[0] + 1))
                                    elif h.type in ('arrow_function', 'function_expression', 'function'):
                                        h_calls.extend(_calls_in_subtree(h, src))
                                routes.append({
                                    'router': obj_name,
                                    'method': 'ANY' if prop_name.lower() == 'all' else prop_name.upper(),
                                    'path': rpath,
                                    'line': line,
                                    'handler': h_names[-1] if h_names else 'route handler',
                                    'handler_calls_raw': h_calls,
                                })

            # HTTP client calls: fetch(url, opts) or client.get/post/put/patch/delete(url, ...)
            if args is not None:
                named = [c for c in args.named_children]
                if named:
                    is_fetch = fn.type == 'identifier' and fn_text == 'fetch'
                    is_client_http = (
                        fn.type == 'member_expression'
                        and fn.child_by_field_name('object') is not None
                        and fn.child_by_field_name('property') is not None
                        and _node_text(fn.child_by_field_name('property'), src).lower() in CLIENT_CALL_METHODS
                        and _node_text(fn.child_by_field_name('object'), src) not in ('app', 'router', 'server', 'fastify', 'hono')
                    )
                    if is_fetch or is_client_http:
                        raw_url = _resolve_url_node(named[0], src, bases)
                        if raw_url:
                            caller = None
                            if is_client_http:
                                caller = _node_text(fn.child_by_field_name('object'), src)
                                if caller in bases and not raw_url.startswith(('http://', 'https://')):
                                    raw_url = bases[caller].rstrip('/') + '/' + raw_url.lstrip('/')
                                method = _node_text(fn.child_by_field_name('property'), src).upper()
                            else:
                                method = 'GET'
                                if len(named) >= 2 and named[1].type == 'object':
                                    for pair in named[1].named_children:
                                        if pair.type == 'pair':
                                            k = pair.child_by_field_name('key')
                                            v = pair.child_by_field_name('value')
                                            if k and _node_text(k, src) == 'method':
                                                m_val = _unquote(v, src)
                                                if m_val:
                                                    method = m_val.upper()
                            http_requests.append({
                                'caller': caller or 'fetch',
                                'method': method,
                                'raw_url': raw_url,
                                'line': line,
                            })

    return {
        'parser': 'tree-sitter',
        'imports': imports,
        'declared_symbols': sorted(declared_symbols)[:30],
        'jsx_tags': jsx_tags,
        'has_jsx': has_jsx,
        'has_react': has_react,
        'calls': calls,
        'http_requests': http_requests,
        'bases': bases,
        'routes': routes,
        'uses': uses,
        'static_mounts': static_mounts,
        'entry_hint': entry_hint,
        'config_hint': config_hint,
        'orm_hint': orm_hint,
    }


def _extract_with_regex(path: str, text: str) -> dict:
    """Bounded regex fallback when tree-sitter is unavailable."""
    imports: list[dict] = []
    imp_pat = re.compile(r'''(?m)^\s*import\s+(.+?)\s+from\s+["']([^"']+)["']|\b(?:const|let|var)\s+(\{[^}]+\}|[A-Za-z_$][\w$]*)\s*=\s*require\(\s*["']([^"']+)["']\s*\)''')
    for m in imp_pat.finditer(text):
        raw, target = m.group(1), m.group(2)
        if raw is None:
            raw, target = m.group(3), m.group(4)
        line = text.count('\n', 0, m.start()) + 1
        raw = (raw or '').strip()
        if raw.startswith('{'):
            blocks = [raw[1:raw.find('}')]]
        else:
            blocks = re.findall(r'\{([^}]+)\}', raw)
            default = raw.split(',', 1)[0].strip()
            if not blocks and re.fullmatch(r'[A-Za-z_$][\w$]*', default):
                imports.append({'target': target, 'imported': 'default', 'local': default, 'line': line, 'is_type': False})
        for block in blocks:
            for part in block.split(','):
                names = part.strip().split()
                if not names:
                    continue
                imported = names[0]
                local = names[-1] if len(names) > 1 and names[-2] == 'as' else imported
                imports.append({'target': target, 'imported': imported, 'local': local, 'line': line, 'is_type': False})

    decls = re.findall(
        r'(?m)\b(?:function|class)\s+([A-Za-z_$][A-Za-z0-9_$]*)|\b(?:const|let|var)\s+([A-Z][A-Za-z0-9_$]*)\s*(?::[^=\n]+)?=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)?\s*=>',
        text,
    )
    symbols = sorted({a or b for a, b in decls if a or b})[:30]
    jsx_matches = [(m.group(1), text.count('\n', 0, m.start()) + 1) for m in re.finditer(r'<([A-Z][A-Za-z0-9_$]*)(?:\s|/?>)', text)]
    has_react = bool(re.search(r'''(?:from\s+["']react["']|require\(["']react["']\)|\bReact\.createElement\s*\()''', text))
    return {
        'parser': 'regex',
        'imports': imports,
        'declared_symbols': symbols,
        'jsx_tags': jsx_matches,
        'has_jsx': bool(jsx_matches),
        'has_react': has_react,
        'calls': [],
        'http_requests': [],
        'bases': {},
        'routes': [],
        'uses': [],
        'static_mounts': [],
        'entry_hint': bool(re.search(r'\b(?:app|server)\.listen\s*\(|\bcreateServer\s*\(|\bexpress\s*\(\s*\)', text)),
        'config_hint': bool(re.search(r'\b(?:process\.env|dotenv\.config)\b', text)),
        'orm_hint': bool(re.search(r'\b(?:new\s+Schema|mongoose\.model|PrismaClient|sequelize\.define)\b', text)),
    }


def extract_js_module(path: str, text: str) -> dict:
    """Parse a JS/TS/JSX/TSX module and return extracted architectural signals."""
    if TREE_SITTER_AVAILABLE:
        try:
            res = _extract_with_treesitter(path, text)
            if res is not None:
                return res
        except (ValueError, RecursionError, MemoryError):
            pass
    return _extract_with_regex(path, text)
