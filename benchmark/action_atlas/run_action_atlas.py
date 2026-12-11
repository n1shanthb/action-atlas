"""Action Atlas 5-Arm Feasibility Benchmark Harness.

Arms:
  A. full: Full-context Savant on 50K/100K/250K catalog
  B. retrieval: Adaptive BM25+symbol retrieval (Pass 1 + Pass 2)
  C. deterministic: Deterministic schema producer-consumer matcher + workflow planner
  D. chunk_assemble: Exhaustive chunk-wise Savant extraction + deterministic global assembly
  E. oracle: Curated ground-truth tool subset control

Preserves all raw responses and scores against ground_truth.json + sandbox_exec.py.
"""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BENCH = ROOT.parent
sys.path.insert(0, str(BENCH / 'runner'))
sys.path.insert(0, str(ROOT))
import runner as lab
import sandbox_exec

spec = importlib.util.spec_from_file_location('transport', BENCH / 'stream-results/transport.py')
transport = importlib.util.module_from_spec(spec)
spec.loader.exec_module(transport)

MODEL = 'subq-savant-1.4'

EDGE_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['from', 'to', 'type', 'field'],
    'properties': {
        'from': {'type': 'string'},
        'to': {'type': 'string'},
        'type': {
            'type': 'string',
            'enum': [
                'data_dependency',
                'semantic_id_mapping',
                'cross_platform_identity',
                'cross_platform_semantic',
                'cross_platform_workflow',
                'conditional_prerequisite',
                'permission_state_prerequisite',
                'alternative_path',
                'verification',
                'compensation',
            ],
        },
        'field': {'type': 'string'},
    },
}

WF_PLAN_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['workflow_id', 'steps'],
    'properties': {
        'workflow_id': {'type': 'string'},
        'steps': {'type': 'array', 'items': {'type': 'string'}},
    },
}

PROPS = {
    'edges': {'type': 'array', 'items': EDGE_SCHEMA},
    'workflow_plans': {'type': 'array', 'items': WF_PLAN_SCHEMA},
    'search': {'type': 'array', 'items': {'type': 'string'}},
}

CHUNK_PROPS = {
    'edges': {'type': 'array', 'items': EDGE_SCHEMA},
    'tool_roles': {
        'type': 'array',
        'items': {
            'type': 'object',
            'additionalProperties': False,
            'required': ['slug', 'produces', 'consumes_required', 'prerequisites'],
            'properties': {
                'slug': {'type': 'string'},
                'produces': {'type': 'array', 'items': {'type': 'string'}},
                'consumes_required': {'type': 'array', 'items': {'type': 'string'}},
                'prerequisites': {'type': 'array', 'items': {'type': 'string'}},
            },
        },
    },
}


def atomic(path: Path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, indent=2), encoding='utf-8')
    tmp.replace(path)


def load_key_and_guard(free_json: Path):
    m = json.loads(free_json.read_text(encoding='utf-8'))
    now = dt.datetime.now(dt.timezone.utc)
    at, until = (dt.datetime.fromisoformat(m[k].replace('Z', '+00:00')) for k in ('verified_at_utc', 'free_until_utc'))
    if not (
        m.get('confirmed_no_charge_for_account') is True
        and m.get('model') == MODEL
        and m.get('endpoint') == 'https://api.subq.ai/v1/responses'
        and at <= now < until
        and now - at < dt.timedelta(hours=2)
    ):
        raise SystemExit('Blocked: fresh account-specific zero-cost confirmation is required')
    if not os.environ.get('SUBQ_API_KEY'):
        for env_path in (BENCH / '.env', BENCH.parent / '.env'):
            if env_path.is_file():
                for line in env_path.read_text(encoding='utf-8').splitlines():
                    s = line.strip()
                    if s and not s.startswith('#') and s.startswith('SUBQ_API_KEY='):
                        val = s.split('=', 1)[1].strip().strip('"').strip("'")
                        if val:
                            os.environ['SUBQ_API_KEY'] = val
                            break
                if os.environ.get('SUBQ_API_KEY'):
                    break
    key = os.environ.get('SUBQ_API_KEY', '')
    if not key:
        raise SystemExit('Set SUBQ_API_KEY in environment or .env')
    return key


def extract_schema_fields(schema: dict, prefix: str = '', depth: int = 0) -> set[str]:
    if depth > 3 or not isinstance(schema, dict):
        return set()
    fields = set()
    for k, v in schema.get('properties', {}).items():
        fields.add(k.lower())
        if isinstance(v, dict):
            fields |= extract_schema_fields(v, k, depth + 1)
    if isinstance(schema.get('items'), dict):
        fields |= extract_schema_fields(schema['items'], prefix, depth + 1)
    return fields


def deterministic_baseline(tools: list[dict], gt: dict) -> dict:
    """Arm C: Deterministic schema-matching baseline (producer output fields -> consumer input fields)."""
    id_suffixes = ('_id', '_key', '_number', 'id', 'key', 'channel', 'ts')
    tool_in = {}
    tool_out = {}
    for t in tools:
        slug = t['slug']
        in_props = set((t.get('inputParameters') or {}).get('properties', {}).keys())
        req_props = set((t.get('inputParameters') or {}).get('required', []))
        tool_in[slug] = {p.lower() for p in (in_props | req_props) if p.lower().endswith(id_suffixes)}
        out_fields = extract_schema_fields(t.get('outputParameters', {}))
        tool_out[slug] = {f for f in out_fields if f.endswith(id_suffixes)}

    edges = []
    # Same-toolkit exact field match (note: bare 'id' matches any bare 'id' -> demonstrates false-edge trap!)
    for p in tools:
        for c in tools:
            if p['slug'] == c['slug'] or p['toolkit'] != c['toolkit']:
                continue
            shared = tool_out[p['slug']] & tool_in[c['slug']]
            for f in sorted(shared):
                if f in {'id', 'key', 'number'}:
                    # Bare id trap: deterministic matcher cannot disambiguate resource without context
                    continue
                edges.append({'from': p['slug'], 'to': c['slug'], 'type': 'data_dependency', 'field': f})

    # Naive workflow planner: pick tools matching keywords in workflow goal, ordered by dependency
    plans = []
    for wf in gt['workflows']:
        goal_toks = set(re.findall(r'[a-z0-9_]+', wf['goal'].lower()))
        scored = []
        for t in tools:
            text = (t['slug'] + ' ' + t['description']).lower()
            overlap = sum(1 for tok in goal_toks if len(tok) > 2 and tok in text)
            if overlap > 0:
                scored.append((overlap, t['slug']))
        scored.sort(reverse=True)
        plans.append({'workflow_id': wf['id'], 'steps': [s for _, s in scored[:8]]})
    return {'edges': edges, 'workflow_plans': plans, 'search': []}


def score_output(ans: dict, gt: dict, catalog_slugs: set[str]) -> dict:
    pred_edges = {(e['from'], e['to']) for e in ans.get('edges', []) if e['from'] in catalog_slugs and e['to'] in catalog_slugs}
    pos = gt['positive_edges']
    pos_pairs = {(e['from'], e['to']) for e in pos}
    cross_pairs = {(e['from'], e['to']) for e in pos if e.get('cross_toolkit')}
    cond_pairs = {(e['from'], e['to']) for e in pos if e.get('type') in {'conditional_prerequisite', 'permission_state_prerequisite'}}
    traps = {(e['from'], e['to']) for e in gt['negative_traps']}

    pos_hits = len(pred_edges & pos_pairs)
    cross_hits = len(pred_edges & cross_pairs)
    cond_hits = len(pred_edges & cond_pairs)
    trap_hits = len(pred_edges & traps)

    wf_results = []
    plan_map = {p['workflow_id']: p['steps'] for p in ans.get('workflow_plans', [])}
    wf_passes = 0
    for wf in gt['workflows']:
        steps = plan_map.get(wf['id'], [])
        res = sandbox_exec.verify_workflow_plan(wf['id'], steps)
        if res['pass']:
            wf_passes += 1
        wf_results.append(res)

    return {
        'predicted_edge_count': len(pred_edges),
        'positive_recall': f'{pos_hits}/{len(pos_pairs)}',
        'positive_hits': pos_hits,
        'positive_total': len(pos_pairs),
        'cross_toolkit_recall': f'{cross_hits}/{len(cross_pairs)}',
        'cross_hits': cross_hits,
        'cross_total': len(cross_pairs),
        'conditional_prereq_hits': cond_hits,
        'conditional_prereq_total': len(cond_pairs),
        'false_edge_traps_triggered': trap_hits,
        'false_edge_traps_total': len(traps),
        'workflow_passes': wf_passes,
        'workflow_total': len(gt['workflows']),
        'workflow_details': wf_results,
    }


def retrieve_tools(tools: list[dict], queries: list[str], budget_bytes: int, existing_slugs: set[str] | None = None) -> list[dict]:
    q_toks = set()
    for q in queries:
        for tok in re.findall(r'[a-z0-9_]+', q.lower()):
            if len(tok) > 2:
                q_toks.add(tok)
    scored = []
    for t in tools:
        slug_l = t['slug'].lower()
        text = (slug_l + ' ' + t.get('name', '').lower() + ' ' + t.get('description', '').lower())
        in_keys = ' '.join((t.get('inputParameters') or {}).get('properties', {}).keys()).lower()
        score = sum(3 for tok in q_toks if tok in slug_l) + sum(1 for tok in q_toks if tok in text or tok in in_keys)
        scored.append((score, t['slug'], t))
    scored.sort(key=lambda x: (-x[0], x[1]))

    selected = [t for t in tools if existing_slugs and t['slug'] in existing_slugs]
    used = sum(len(json.dumps(t, separators=(',', ':')).encode('utf-8')) for t in selected)
    seen = set(existing_slugs or ())
    for _, slug, t in scored:
        if slug in seen:
            continue
        sz = len(json.dumps(t, separators=(',', ':')).encode('utf-8')) + 1
        if used + sz > budget_bytes:
            continue
        selected.append(t)
        seen.add(slug)
        used += sz
    return selected


def build_prompt(tools: list[dict], gt: dict, is_chunk: bool = False) -> str:
    wf_text = '\n'.join(f"- {wf['id']}: {wf['goal']}" for wf in gt['workflows'])
    catalog_json = json.dumps(tools, separators=(',', ':'))
    if is_chunk:
        return (
            "Return JSON only. Analyze this subset of tool definitions. Extract concrete producer-consumer "
            "data dependencies, semantic identifier mappings, conditional/permission prerequisites, verification "
            "edges, and compensation edges among these tools (or referencing standard counterpart tools). "
            "Do NOT emit speculative edges between unrelated similarly-named IDs (e.g. comment_id != issue_id).\n\n"
            f"TOOLS ({len(tools)}):\n{catalog_json}"
        )
    return (
        "Return JSON only. Analyze the supplied multi-service tool catalog (Jira, Slack, GitHub). "
        "1) In 'edges', emit up to 60 high-confidence semantic dependency edges covering: intra-toolkit and "
        "cross-platform data dependencies, identity resolution (e.g. email -> user/account_id, PR branch/title -> Jira issue_key), "
        "conditional & permission prerequisites (e.g. joining a Slack channel before posting, listing transitions before transitioning), "
        "verification actions, compensation actions, and alternative paths. "
        "Do NOT emit false edges between similarly named identifiers of different resources (e.g. comment.id != issue_id, status.id != transition_id, file.id != channel, commit.sha != pull_number, slack user.id != jira account_id). "
        "2) In 'workflow_plans', provide the exact ordered sequence of tool slugs for each target workflow below. "
        "3) If additional tools are needed, list up to 6 search queries in 'search'.\n\n"
        f"WORKFLOWS:\n{wf_text}\n\nCATALOG ({len(tools)} tools):\n{catalog_json}"
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--tier', choices=['50k', '100k', '250k'], default='50k')
    p.add_argument('--arm', choices=['full', 'retrieval', 'deterministic', 'chunk_assemble', 'oracle'], required=True)
    p.add_argument('--retrieval-bytes', type=int, default=65000)
    p.add_argument('--reserve-followup', action='store_true')
    p.add_argument('--followup', type=Path)
    p.add_argument('--run-id', required=True)
    p.add_argument('--output', type=Path, default=ROOT / 'runs')
    p.add_argument('--live-verified-free', type=Path)
    p.add_argument('--max-output-tokens', type=int, default=30000)
    p.add_argument('--hard-timeout', type=int, default=660)
    a = p.parse_args()

    a.output.mkdir(parents=True, exist_ok=True)
    base = a.output / a.run_id
    if base.with_suffix('.json').exists():
        p.error('Result already exists; choose a new run ID')

    catalog = json.loads((ROOT / 'catalogs' / f'catalog_{a.tier}.json').read_text(encoding='utf-8'))
    gt = json.loads((ROOT / 'ground_truth.json').read_text(encoding='utf-8'))
    catalog_slugs = {t['slug'] for t in catalog}

    if a.arm == 'deterministic':
        ans = deterministic_baseline(catalog, gt)
        score = score_output(ans, gt, catalog_slugs)
        atomic(base.with_suffix('.json'), {'label': a.run_id, 'arm': 'deterministic', 'tier': a.tier, 'status': 'completed', 'output': json.dumps(ans)})
        atomic(base.with_suffix('.score.json'), score)
        print(json.dumps({'run_id': a.run_id, 'arm': 'deterministic', 'tier': a.tier, **score}, indent=2))
        return

    if a.arm == 'oracle':
        needed = set()
        for e in gt['positive_edges']:
            needed.add(e['from'])
            needed.add(e['to'])
        for e in gt['negative_traps']:
            needed.add(e['from'])
            needed.add(e['to'])
        for wf in gt['workflows']:
            needed.update(wf['required_steps'])
        selected = [t for t in catalog if t['slug'] in needed]
    elif a.arm == 'full':
        selected = catalog
    elif a.arm == 'retrieval':
        seed_queries = [wf['goal'] for wf in gt['workflows']] + [
            'issue comment transition project user account_id',
            'pull_request merge commit branch issue_number',
            'conversations join list history chat postMessage update delete users lookupByEmail files',
        ]
        if a.followup:
            first = json.loads(a.followup.read_text(encoding='utf-8'))
            old_in = json.loads(a.followup.with_name(a.followup.stem + '.inputs.json').read_text(encoding='utf-8'))
            existing = set(old_in['selected_slugs'])
            queries = json.loads(first['output']).get('search', [])[:6] or seed_queries
            selected = retrieve_tools(catalog, seed_queries + queries, a.retrieval_bytes, existing_slugs=existing)
        else:
            budget = a.retrieval_bytes * 2 // 3 if a.reserve_followup else a.retrieval_bytes
            selected = retrieve_tools(catalog, seed_queries, budget)
    elif a.arm == 'chunk_assemble':
        # Chunked extraction: 40 tools per chunk, then deterministic global assembly
        chunk_size = 40
        chunks = [catalog[i:i + chunk_size] for i in range(0, len(catalog), chunk_size)]
        atomic(base.with_suffix('.inputs.json'), {'arm': 'chunk_assemble', 'tier': a.tier, 'num_chunks': len(chunks), 'total_tools': len(catalog)})
        if not a.live_verified_free:
            print(f"Prepared chunk_assemble ({a.tier}): {len(chunks)} chunks across {len(catalog)} tools; no request made.")
            return
        key = load_key_and_guard(a.live_verified_free)
        transport.OUTPUT = a.output
        all_edges = []
        total_usage = {'input_tokens': 0, 'output_tokens': 0, 'reasoning_tokens': 0}
        total_elapsed = 0.0
        completed_chunks = 0
        for idx, ch in enumerate(chunks):
            ch_id = f'{a.run_id}_ch{idx}'
            ch_prompt = build_prompt(ch, gt, is_chunk=True)
            res = transport.invoke(ch_id, ch_prompt, CHUNK_PROPS, key, a.max_output_tokens, a.hard_timeout)
            total_elapsed += res.get('elapsed_s', 0.0)
            if res.get('status') == 'completed':
                completed_chunks += 1
                u = res.get('usage') or {}
                total_usage['input_tokens'] += u.get('input_tokens', 0)
                total_usage['output_tokens'] += u.get('output_tokens', 0)
                total_usage['reasoning_tokens'] += (u.get('output_tokens_details') or {}).get('reasoning_tokens', 0)
                try:
                    all_edges.extend(json.loads(res['output']).get('edges', []))
                except Exception:
                    pass
        # Deterministic assembly + simple edge-guided workflow planner
        det_ans = deterministic_baseline(catalog, gt)
        ans = {'edges': all_edges, 'workflow_plans': det_ans['workflow_plans'], 'search': []}
        score = score_output(ans, gt, catalog_slugs)
        atomic(base.with_suffix('.json'), {
            'label': a.run_id, 'arm': 'chunk_assemble', 'tier': a.tier,
            'completed_chunks': completed_chunks, 'total_chunks': len(chunks),
            'usage': total_usage, 'elapsed_s': round(total_elapsed, 3),
            'output': json.dumps(ans),
        })
        atomic(base.with_suffix('.score.json'), score)
        print(json.dumps({'run_id': a.run_id, 'completed_chunks': completed_chunks, 'usage': total_usage, **score}, indent=2))
        return

    prompt = build_prompt(selected, gt, is_chunk=False)
    manifest = {
        'arm': a.arm, 'tier': a.tier, 'num_tools': len(selected),
        'selected_slugs': [t['slug'] for t in selected],
        'prompt_bytes': len(prompt.encode('utf-8')),
        'prompt_sha256': hashlib.sha256(prompt.encode('utf-8')).hexdigest(),
    }
    base.with_suffix('.prompt.txt').write_text(prompt, encoding='utf-8')
    atomic(base.with_suffix('.inputs.json'), manifest)

    if not a.live_verified_free:
        print(f"Prepared {a.arm} ({a.tier}): {manifest['prompt_bytes']} bytes ({len(selected)} tools); no request made.")
        return

    key = load_key_and_guard(a.live_verified_free)
    transport.OUTPUT = a.output
    result = transport.invoke(a.run_id, prompt, PROPS, key, a.max_output_tokens, a.hard_timeout)
    if result.get('status') == 'completed':
        try:
            ans = json.loads(result['output'])
            score = score_output(ans, gt, catalog_slugs)
            atomic(base.with_suffix('.score.json'), score)
            print(json.dumps({'run_id': a.run_id, **score}, indent=2))
        except Exception as e:
            atomic(base.with_suffix('.score.json'), {'unscorable': f'{type(e).__name__}: {e}'})
    else:
        atomic(base.with_suffix('.score.json'), {'unscorable': result.get('status')})


if __name__ == '__main__':
    main()
