"""Build authentic multi-service (Jira + Slack + GitHub) catalogs at ~50K, ~100K, and ~250K tokens."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW_JIRA = Path(r'E:\litmusreal\dep-graph\tests\fixtures\jira_catalog.json')
RAW_GITHUB = Path(r'E:\litmusreal\dep-graph\github_catalog.json')
RAW_SLACK = ROOT / 'raw' / 'slack_openapi.json'
OUT_DIR = ROOT / 'catalogs'

CORE_GITHUB_SLUGS = {
    'GITHUB_LIST_REPOSITORY_ISSUES',
    'GITHUB_GET_AN_ISSUE',
    'GITHUB_CREATE_AN_ISSUE',
    'GITHUB_UPDATE_AN_ISSUE',
    'GITHUB_CREATE_AN_ISSUE_COMMENT',
    'GITHUB_DELETE_AN_ISSUE_COMMENT',
    'GITHUB_LIST_ISSUE_COMMENTS',
    'GITHUB_LIST_PULL_REQUESTS',
    'GITHUB_GET_A_PULL_REQUEST',
    'GITHUB_CREATE_A_PULL_REQUEST',
    'GITHUB_MERGE_A_PULL_REQUEST',
    'GITHUB_LIST_COMMITS',
    'GITHUB_GET_A_USER',
    'GITHUB_GET_THE_AUTHENTICATED_USER',
    'GITHUB_LIST_REPOSITORIES_FOR_THE_AUTHENTICATED_USER',
    'GITHUB_GET_A_REPOSITORY',
    'GITHUB_LIST_BRANCHES',
    'GITHUB_GET_A_BRANCH',
    'GITHUB_LIST_WORKFLOW_RUNS_FOR_A_REPOSITORY',
    'GITHUB_GET_A_WORKFLOW_RUN',
}

CORE_SLACK_PATHS = {
    '/conversations.list',
    '/conversations.info',
    '/conversations.history',
    '/conversations.join',
    '/conversations.create',
    '/conversations.archive',
    '/chat.postMessage',
    '/chat.update',
    '/chat.delete',
    '/users.list',
    '/users.info',
    '/users.lookupByEmail',
    '/files.list',
    '/files.info',
    '/reactions.add',
    '/pins.add',
}


def compact_schema(s, depth: int = 0):
    if depth > 4 or not isinstance(s, dict):
        return {}
    out = {}
    if 'type' in s:
        out['type'] = s['type']
    if 'enum' in s and isinstance(s['enum'], list):
        out['enum'] = s['enum'][:12]
    if 'description' in s and isinstance(s['description'], str):
        out['description'] = s['description'][:120]
    if 'required' in s and isinstance(s['required'], list):
        out['required'] = s['required']
    if 'properties' in s and isinstance(s['properties'], dict):
        out['properties'] = {k: compact_schema(v, depth + 1) for k, v in list(s['properties'].items())[:35]}
    if 'items' in s and isinstance(s['items'], dict):
        out['items'] = compact_schema(s['items'], depth + 1)
    for kw in ('anyOf', 'oneOf', 'allOf'):
        if kw in s and isinstance(s[kw], list) and s[kw]:
            out[kw] = [compact_schema(x, depth + 1) for x in s[kw][:4]]
    return out


def simplify_tool(t: dict, toolkit_override: str | None = None) -> dict:
    tk = toolkit_override or (t.get('toolkit', {}).get('slug') if isinstance(t.get('toolkit'), dict) else t.get('toolkit')) or 'unknown'
    return {
        'slug': t['slug'],
        'name': t.get('name', t['slug']),
        'toolkit': tk,
        'description': (t.get('description') or '')[:240],
        'inputParameters': compact_schema(t.get('inputParameters', {})),
        'outputParameters': compact_schema(t.get('outputParameters', {})),
    }


def resolve_ref(spec: dict, obj, depth: int = 0):
    if depth > 4 or not isinstance(obj, dict):
        return obj
    if '$ref' in obj:
        ref = obj['$ref']
        if ref.startswith('#/'):
            cur = spec
            for part in ref[2:].split('/'):
                cur = cur.get(part, {}) if isinstance(cur, dict) else {}
            return resolve_ref(spec, cur, depth + 1)
    out = {}
    for k, v in obj.items():
        if isinstance(v, dict):
            out[k] = resolve_ref(spec, v, depth + 1)
        elif isinstance(v, list):
            out[k] = [resolve_ref(spec, x, depth + 1) for x in v[:10]]
        else:
            out[k] = v
    return out


def convert_slack(spec: dict) -> list[dict]:
    tools = []
    for path, methods in sorted(spec.get('paths', {}).items()):
        for method, op in sorted(methods.items()):
            if method.lower() not in {'get', 'post', 'put', 'delete', 'patch'} or not isinstance(op, dict):
                continue
            slug = 'SLACK_' + path.strip('/').replace('.', '_').replace('-', '_').upper()
            props = {}
            required = []
            for p in op.get('parameters', []):
                p = resolve_ref(spec, p)
                pname = p.get('name')
                if not pname or pname == 'token':
                    continue
                if p.get('in') == 'body' and isinstance(p.get('schema'), dict):
                    s = resolve_ref(spec, p['schema'])
                    for bk, bv in s.get('properties', {}).items():
                        props[bk] = bv
                    required.extend(s.get('required', []))
                else:
                    props[pname] = {k: v for k, v in p.items() if k in {'type', 'description', 'enum'}}
                    if p.get('required'):
                        required.append(pname)
            resp200 = (op.get('responses') or {}).get('200', {})
            out_schema = resolve_ref(spec, resp200.get('schema', {})) if isinstance(resp200, dict) else {}
            tools.append({
                'slug': slug,
                'name': op.get('summary') or path.strip('/'),
                'toolkit': 'slack',
                'path': path,
                'method': method.upper(),
                'description': (op.get('description') or op.get('summary') or '')[:240],
                'inputParameters': compact_schema({'type': 'object', 'properties': props, 'required': sorted(set(required))}),
                'outputParameters': compact_schema(out_schema),
            })
    return tools


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    jira = [simplify_tool(t, 'jira') for t in json.loads(RAW_JIRA.read_text(encoding='utf-8'))]
    github_raw = json.loads(RAW_GITHUB.read_text(encoding='utf-8'))
    github_all = [simplify_tool(t, 'github') for t in github_raw]
    github_sorted = sorted(github_all, key=lambda t: (t['slug'] not in CORE_GITHUB_SLUGS, t['slug']))

    slack_spec = json.loads(RAW_SLACK.read_text(encoding='utf-8'))
    slack_all = convert_slack(slack_spec)
    core_slack_slugs = {'SLACK_' + p.strip('/').replace('.', '_').replace('-', '_').upper() for p in CORE_SLACK_PATHS}
    slack_sorted = sorted(slack_all, key=lambda t: (t['slug'] not in core_slack_slugs, t['slug']))

    tiers = [
        ('50k', 165_000),
        ('100k', 330_000),
        ('250k', 825_000),
    ]
    for name, target_bytes in tiers:
        # Always include all 27 Jira tools + all core Slack/GitHub tools, then interleave Slack & GitHub up to target_bytes
        selected = list(jira)
        core_gh = [t for t in github_sorted if t['slug'] in CORE_GITHUB_SLUGS]
        core_sl = [t for t in slack_sorted if t['slug'] in core_slack_slugs]
        selected.extend(core_sl)
        selected.extend(core_gh)
        used = len(json.dumps(selected, separators=(',', ':')).encode('utf-8'))

        rest_sl = [t for t in slack_sorted if t['slug'] not in core_slack_slugs]
        rest_gh = [t for t in github_sorted if t['slug'] not in CORE_GITHUB_SLUGS]
        i_sl, i_gh = 0, 0
        while i_sl < len(rest_sl) or i_gh < len(rest_gh):
            added = False
            for src_list, idx_name in ((rest_sl, 'sl'), (rest_gh, 'gh')):
                idx = i_sl if idx_name == 'sl' else i_gh
                if idx < len(src_list):
                    item = src_list[idx]
                    sz = len(json.dumps(item, separators=(',', ':')).encode('utf-8')) + 1
                    if used + sz <= target_bytes:
                        selected.append(item)
                        used += sz
                        added = True
                    if idx_name == 'sl':
                        i_sl += 1
                    else:
                        i_gh += 1
            if not added:
                break

        out_path = OUT_DIR / f'catalog_{name}.json'
        payload = json.dumps(selected, indent=2)
        out_path.write_text(payload, encoding='utf-8')
        compact_bytes = len(json.dumps(selected, separators=(',', ':')).encode('utf-8'))
        counts = {}
        for t in selected:
            counts[t['toolkit']] = counts.get(t['toolkit'], 0) + 1
        print(f"Tier {name}: {len(selected)} tools {counts}, compact_bytes={compact_bytes}, pretty_bytes={len(payload.encode('utf-8'))}")


if __name__ == '__main__':
    main()
