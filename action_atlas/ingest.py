"""Generic, provider-agnostic ingestion for OpenAPI v2/v3, MCP tools/list, and Composio-style catalogs."""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path
from typing import Any


def extract_nested_schema_paths(schema: Any, prefix: str = '', depth: int = 0) -> list[dict]:
    """Bounded nested schema representation preserving field paths, array element types, and resource ID semantics."""
    if depth > 3 or not isinstance(schema, dict):
        return []
    paths: list[dict] = []
    props = schema.get('properties') or {}
    if isinstance(props, dict):
        for k, v in list(props.items())[:25]:
            p = f'{prefix}.{k}' if prefix else k
            t = v.get('type', 'any') if isinstance(v, dict) else 'any'
            is_arr = (t == 'array') or (isinstance(v, dict) and 'items' in v)
            elem_type = None
            if is_arr and isinstance(v, dict) and isinstance(v.get('items'), dict):
                elem_type = v['items'].get('type', 'object')
            paths.append({
                'path': p,
                'type': t,
                'is_array': is_arr,
                'element_type': elem_type,
                'is_resource_id': any(h in k.lower() for h in ID_HINTS),
                'requires_selection': is_arr,
            })
            if isinstance(v, dict):
                paths.extend(extract_nested_schema_paths(v, p, depth + 1))
    items = schema.get('items')
    if isinstance(items, dict):
        paths.extend(extract_nested_schema_paths(items, f'{prefix}[]' if prefix else '[]', depth + 1))
    return paths[:40]


def compact_schema(s: Any, depth: int = 0) -> dict:
    if depth > 3 or not isinstance(s, dict):
        return {}
    out: dict[str, Any] = {}
    if 'type' in s:
        out['type'] = s['type']
    if 'format' in s and isinstance(s['format'], str):
        out['format'] = s['format']
    if 'enum' in s and isinstance(s['enum'], list):
        out['enum'] = s['enum'][:8]
    if 'description' in s and isinstance(s['description'], str):
        out['description'] = s['description'][:80]
    if 'required' in s and isinstance(s['required'], list):
        out['required'] = s['required'][:20]
    if 'properties' in s and isinstance(s['properties'], dict):
        out['properties'] = {
            k: compact_schema(v, depth + 1)
            for k, v in list(s['properties'].items())[:15]
        }
    if 'items' in s and isinstance(s['items'], dict):
        out['items'] = compact_schema(s['items'], depth + 1)
    for kw in ('anyOf', 'oneOf', 'allOf'):
        if kw in s and isinstance(s[kw], list) and s[kw]:
            out[kw] = [compact_schema(x, depth + 1) for x in s[kw][:2]]
    return out


def _resolve_ref(spec: dict, obj: Any, depth: int = 0) -> Any:
    if depth > 5 or not isinstance(obj, dict):
        return obj
    if '$ref' in obj and isinstance(obj['$ref'], str) and obj['$ref'].startswith('#/'):
        cur: Any = spec
        for part in obj['$ref'][2:].split('/'):
            part = part.replace('~1', '/').replace('~0', '~')
            cur = cur.get(part, {}) if isinstance(cur, dict) else {}
        return _resolve_ref(spec, cur, depth + 1)
    out: dict[str, Any] = {}
    for k, v in obj.items():
        if isinstance(v, dict):
            out[k] = _resolve_ref(spec, v, depth + 1)
        elif isinstance(v, list):
            out[k] = [_resolve_ref(spec, x, depth + 1) for x in v[:12]]
        else:
            out[k] = v
    return out


def _slugify(prefix: str, text: str) -> str:
    clean = re.sub(r'[^A-Za-z0-9]+', '_', text.strip('/')).strip('_').upper()
    return f'{prefix.upper()}_{clean}' if prefix else clean


def ingest_openapi(spec: dict, toolkit_name: str | None = None, max_tools: int | None = None) -> list[dict]:
    title = (spec.get('info') or {}).get('title', 'openapi')
    tk = (toolkit_name or re.sub(r'[^a-z0-9]+', '_', title.lower()).strip('_') or 'openapi')
    tools: list[dict] = []
    for path, methods in sorted((spec.get('paths') or {}).items()):
        if not isinstance(methods, dict):
            continue
        path_params = methods.get('parameters', []) if isinstance(methods.get('parameters'), list) else []
        for method, op in sorted(methods.items()):
            if method.lower() not in {'get', 'post', 'put', 'delete', 'patch'} or not isinstance(op, dict):
                continue
            op_id = op.get('operationId')
            slug = _slugify(tk, op_id or f'{method}_{path}')
            props: dict[str, Any] = {}
            required: list[str] = []

            for p in [*path_params, *(op.get('parameters') or [])]:
                p = _resolve_ref(spec, p)
                if not isinstance(p, dict):
                    continue
                pname = p.get('name')
                if not pname or pname.lower() in {'token', 'authorization'}:
                    continue
                if p.get('in') == 'body' and isinstance(p.get('schema'), dict):
                    s = _resolve_ref(spec, p['schema'])
                    for bk, bv in (s.get('properties') or {}).items():
                        props[bk] = bv
                    required.extend(s.get('required') or [])
                else:
                    schema_part = _resolve_ref(spec, p.get('schema') or {})
                    entry = {k: v for k, v in p.items() if k in {'type', 'description', 'enum', 'format'}}
                    if isinstance(schema_part, dict):
                        for k in ('type', 'enum', 'format'):
                            if k in schema_part and k not in entry:
                                entry[k] = schema_part[k]
                    props[pname] = entry
                    if p.get('required'):
                        required.append(pname)

            # OpenAPI v3 requestBody
            req_body = _resolve_ref(spec, op.get('requestBody') or {})
            if isinstance(req_body, dict):
                content = req_body.get('content') or {}
                for media_type in ('application/json', 'application/x-www-form-urlencoded'):
                    if media_type in content and isinstance(content[media_type], dict):
                        s = _resolve_ref(spec, content[media_type].get('schema') or {})
                        if isinstance(s, dict):
                            for bk, bv in (s.get('properties') or {}).items():
                                props[bk] = bv
                            required.extend(s.get('required') or [])
                        break

            # Responses (200 / 201)
            out_schema: dict[str, Any] = {}
            responses = op.get('responses') or {}
            for code in ('200', '201'):
                if code in responses and isinstance(responses[code], dict):
                    resp = _resolve_ref(spec, responses[code])
                    if 'schema' in resp:
                        out_schema = resp['schema']
                    elif isinstance(resp.get('content'), dict):
                        json_c = resp['content'].get('application/json') or {}
                        out_schema = _resolve_ref(spec, json_c.get('schema') or {})
                    break

            node = {
                'id': slug,
                'name': op.get('summary') or op_id or f'{method.upper()} {path}',
                'toolkit': tk,
                'method': method.upper(),
                'path': path,
                'description': (op.get('description') or op.get('summary') or '')[:240],
                'input_schema': compact_schema({'type': 'object', 'properties': props, 'required': sorted(set(required))}),
                'output_schema': compact_schema(out_schema),
                'source_format': 'openapi',
            }
            node['source_digest'] = hashlib.sha256(json.dumps(node, sort_keys=True).encode()).hexdigest()[:16]
            tools.append(node)
            if max_tools and len(tools) >= max_tools:
                return tools
    return tools


def ingest_mcp(data: dict, toolkit_name: str = 'mcp') -> list[dict]:
    tools = []
    for t in data.get('tools', []):
        name = t['name']
        slug = _slugify(toolkit_name, name) if not name.isupper() else name
        node = {
            'id': slug,
            'name': name,
            'toolkit': t.get('toolkit') or toolkit_name,
            'method': 'MCP',
            'path': name,
            'description': (t.get('description') or '')[:240],
            'input_schema': compact_schema(t.get('inputSchema') or {}),
            'output_schema': compact_schema(t.get('outputSchema') or {}),
            'source_format': 'mcp',
        }
        node['source_digest'] = hashlib.sha256(json.dumps(node, sort_keys=True).encode()).hexdigest()[:16]
        tools.append(node)
    return tools


def ingest_catalog_list(items: list[dict], toolkit_override: str | None = None) -> list[dict]:
    tools = []
    for t in items:
        tk = toolkit_override or (t.get('toolkit', {}).get('slug') if isinstance(t.get('toolkit'), dict) else t.get('toolkit')) or 'catalog'
        slug = t.get('id') or t.get('slug') or _slugify(tk, t.get('name', 'tool'))
        node = {
            'id': slug,
            'name': t.get('name') or slug,
            'toolkit': tk,
            'method': t.get('method', 'ACTION'),
            'path': t.get('path', slug),
            'description': (t.get('description') or '')[:240],
            'input_schema': compact_schema(t.get('input_schema') or t.get('inputParameters') or {}),
            'output_schema': compact_schema(t.get('output_schema') or t.get('outputParameters') or {}),
            'source_format': t.get('source_format', 'catalog'),
        }
        node['source_digest'] = hashlib.sha256(json.dumps(node, sort_keys=True).encode()).hexdigest()[:16]
        tools.append(node)
    return tools


def ingest_file(path: Path, toolkit_name: str | None = None, max_tools: int | None = None) -> list[dict]:
    if not path.is_file():
        raise FileNotFoundError(f'Catalog file not found: {path}')
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        raise ValueError(f'Malformed JSON in {path.name}: {exc}') from exc
    return ingest_payload(raw, toolkit_name=toolkit_name or path.stem, max_tools=max_tools)


def ingest_payload(raw: Any, toolkit_name: str = 'service', max_tools: int | None = None) -> list[dict]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f'Malformed JSON specification: {exc}') from exc
    if isinstance(raw, dict) and ('openapi' in raw or 'swagger' in raw or 'paths' in raw):
        if not isinstance(raw.get('paths'), dict) or not raw['paths']:
            raise ValueError('OpenAPI specification must include a non-empty "paths" object')
        tools = ingest_openapi(raw, toolkit_name=toolkit_name, max_tools=max_tools)
        if not tools:
            raise ValueError('OpenAPI specification contained no supported HTTP operations (GET/POST/PUT/PATCH/DELETE)')
        return tools
    if isinstance(raw, dict) and 'tools' in raw and isinstance(raw['tools'], list):
        if not raw['tools']:
            raise ValueError('MCP specification "tools" array is empty')
        for idx, t in enumerate(raw['tools']):
            if not isinstance(t, dict) or not t.get('name'):
                raise ValueError(f'MCP tool at index {idx} is missing required "name" field')
        return ingest_mcp(raw, toolkit_name=toolkit_name)[:max_tools]
    if isinstance(raw, list):
        if not raw:
            raise ValueError('Tool catalog list is empty')
        for idx, t in enumerate(raw):
            if not isinstance(t, dict) or not (t.get('id') or t.get('slug') or t.get('name')):
                raise ValueError(f'Catalog tool at index {idx} must be an object with "id", "slug", or "name"')
        return ingest_catalog_list(raw, toolkit_override=None)[:max_tools]
    raise ValueError('Unsupported specification format: expected OpenAPI (paths), MCP (tools), or tool catalog list')


def catalog_fingerprint(nodes: list[dict]) -> str:
    """Compute deterministic SHA-256 fingerprint over normalized catalog nodes."""
    canonical = [{'id': n.get('id'), 'toolkit': n.get('toolkit'), 'digest': n.get('source_digest')} for n in sorted(nodes, key=lambda x: x.get('id', ''))]
    return hashlib.sha256(json.dumps(canonical, sort_keys=True).encode('utf-8')).hexdigest()[:16]


MUTATING_VERBS = ('create', 'update', 'delete', 'post', 'put', 'patch', 'merge', 'transition', 'cancel', 'refund', 'join', 'assign', 'add', 'remove', 'archive', 'send')
ID_HINTS = ('id', 'key', 'sid', 'number', 'sha', 'ref', 'email', 'channel', 'ts', 'slug', 'owner', 'repo', 'user', 'account', 'customer', 'service', 'incident', 'charge', 'payment', 'invoice', 'subscription', 'message', 'call')


def _collect_nested_outputs(schema: Any, prefix: str = '', depth: int = 0) -> list[str]:
    if depth > 3 or not isinstance(schema, dict):
        return []
    out: list[str] = []
    props = schema.get('properties') or {}
    if isinstance(props, dict):
        for k, v in props.items():
            path = f'{prefix}.{k}' if prefix else k
            t = v.get('type', 'any') if isinstance(v, dict) else 'any'
            if depth == 0 or any(h in k.lower() for h in ID_HINTS):
                out.append(f'{path}:{t}')
            if isinstance(v, dict):
                out.extend(_collect_nested_outputs(v, path, depth + 1))
    items = schema.get('items')
    if isinstance(items, dict):
        out.extend(_collect_nested_outputs(items, f'{prefix}[]' if prefix else '[]', depth + 1))
    return out


def project_signature(node: dict) -> dict:
    """Loss-aware compact signature projection preserving identity, params, nested outputs, auth, mutation, and source ref."""
    in_s = node.get('input_schema') or {}
    in_props = in_s.get('properties') or {}
    req_set = set(in_s.get('required') or [])

    req_params = []
    opt_params = []
    res_scopes = set()
    for k, v in in_props.items():
        t = v.get('type', 'any') if isinstance(v, dict) else 'any'
        fmt = f"({v['format']})" if isinstance(v, dict) and v.get('format') else ''
        entry = f'{k}:{t}{fmt}'
        if k in req_set:
            req_params.append(entry)
        else:
            opt_params.append(entry)
        if any(h in k.lower() for h in ID_HINTS):
            res_scopes.add(k)
    for r in sorted(req_set):
        if r not in in_props:
            req_params.append(f'{r}:any')
            if any(h in r.lower() for h in ID_HINTS):
                res_scopes.add(r)

    nested_out = _collect_nested_outputs(node.get('output_schema') or {})
    # Keep all ID-bearing nested outputs + top-level keys, capped cleanly
    seen_out = []
    for item in nested_out:
        if item not in seen_out:
            seen_out.append(item)
        if len(seen_out) >= 18:
            break

    method = (node.get('method') or 'ACTION').upper()
    slug_l = node['id'].lower()
    desc_l = (node.get('description') or '').lower()
    is_mut = method in {'POST', 'PUT', 'PATCH', 'DELETE'} or any(v in slug_l for v in MUTATING_VERBS)

    return {
        'id': node['id'],
        'tk': node.get('toolkit', 'unknown'),
        'm': method,
        'p': node.get('path', ''),
        'desc': (node.get('description') or '')[:120],
        'req': req_params[:12],
        'opt': opt_params[:10],
        'out': seen_out,
        'res': sorted(res_scopes)[:10],
        'auth': node.get('auth_requirements') or f"{node.get('toolkit', 'api')}_auth",
        'mut': is_mut,
        'ref': f"{node.get('source_format', 'catalog')}:{node.get('source_digest', '')}",
    }


def project_catalog(nodes: list[dict]) -> list[dict]:
    return [project_signature(n) for n in nodes]
