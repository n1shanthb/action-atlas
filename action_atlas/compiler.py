"""Offline Semantic Action Graph Compiler using Savant + Deterministic Assembly."""
from __future__ import annotations
import importlib.util
import json
import os
from pathlib import Path
from typing import Any

from graph import ActionGraph, VALID_EDGE_TYPES, VALID_CERTAINTY
import ingest

BENCH_TRANSPORT = Path(__file__).resolve().parent.parent / 'benchmark' / 'stream-results' / 'transport.py'

EDGE_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['from', 'to', 'type', 'field', 'transformation', 'condition', 'certainty', 'evidence'],
    'properties': {
        'from': {'type': 'string'},
        'to': {'type': 'string'},
        'type': {'type': 'string', 'enum': sorted(VALID_EDGE_TYPES)},
        'field': {'type': 'string'},
        'transformation': {'type': 'string'},
        'condition': {'type': 'string'},
        'certainty': {'type': 'string', 'enum': sorted(VALID_CERTAINTY)},
        'evidence': {'type': 'string'},
    },
}

COMPILER_PROPS = {
    'edges': {'type': 'array', 'items': EDGE_SCHEMA},
    'notes': {'type': 'array', 'items': {'type': 'string'}},
}


def _load_transport():
    spec = importlib.util.spec_from_file_location('transport', BENCH_TRANSPORT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _resolve_api_key(api_key: str | None = None) -> str:
    if api_key and api_key.strip():
        return api_key.strip()
    return _load_api_key()


def _load_api_key() -> str:
    if not os.environ.get('SUBQ_API_KEY'):
        for p in (Path('.env'), Path(__file__).resolve().parent.parent / '.env'):
            if p.is_file():
                for line in p.read_text(encoding='utf-8').splitlines():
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
        raise RuntimeError('SUBQ_API_KEY not set in environment or .env')
    return key


def compile_deterministic(nodes: list[dict]) -> ActionGraph:
    """Fast deterministic schema-matching compiler (no LLM calls)."""
    id_suffixes = ('_id', '_key', '_number', '_slug', '_sha', '_ref', 'channel', 'ts')
    in_fields: dict[str, set[str]] = {}
    out_fields: dict[str, set[str]] = {}

    def _collect(schema: Any, depth: int = 0) -> set[str]:
        if depth > 3 or not isinstance(schema, dict):
            return set()
        fs = set()
        for k, v in (schema.get('properties') or {}).items():
            kl = k.lower()
            if kl.endswith(id_suffixes) or kl in {'email', 'username', 'owner', 'repo'}:
                fs.add(kl)
            fs |= _collect(v, depth + 1)
        if isinstance(schema.get('items'), dict):
            fs |= _collect(schema['items'], depth + 1)
        return fs

    for n in nodes:
        nid = n['id']
        in_fields[nid] = _collect(n.get('input_schema') or {})
        out_fields[nid] = _collect(n.get('output_schema') or {})

    edges = []
    for p in nodes:
        for c in nodes:
            if p['id'] == c['id'] or p['toolkit'] != c['toolkit']:
                continue
            shared = out_fields[p['id']] & in_fields[c['id']]
            for f in sorted(shared):
                if f in {'id', 'key', 'number', 'owner', 'repo'}:
                    continue
                edges.append({
                    'from': p['id'],
                    'to': c['id'],
                    'type': 'data_dependency',
                    'field': f,
                    'transformation': '',
                    'condition': '',
                    'certainty': 'inferred',
                    'source_mechanism': 'deterministic_schema',
                    'evidence': f'Shared schema field {f} within toolkit {p["toolkit"]}',
                })
    return ActionGraph(
        nodes,
        edges,
        metadata={
            'compiler': 'deterministic_schema',
            'model': 'none (deterministic)',
            'catalog_fingerprint': ingest.catalog_fingerprint(nodes),
            'compilation_config': {'mode': 'deterministic'},
        },
    )


def compile_deterministic_v2(nodes: list[dict]) -> ActionGraph:
    """Improved deterministic compiler using bounded nested schema paths (excluding ambiguous bare IDs)."""
    base = compile_deterministic(nodes)
    edges = list(base.edges)
    in_fields: dict[str, set[str]] = {}
    out_nested: dict[str, set[str]] = {}
    for n in nodes:
        nid = n['id']
        in_fields[nid] = {
            k.lower() for k in ((n.get('input_schema') or {}).get('properties') or {}).keys()
            if k.lower() not in {'id', 'key', 'number', 'owner', 'repo', 'name', 'type', 'status'}
        }
        paths = ingest.extract_nested_schema_paths(n.get('output_schema') or {})
        out_nested[nid] = {
            p['path'].split('.')[-1].lower()
            for p in paths
            if p['is_resource_id'] and not p['is_array']
            and p['path'].split('.')[-1].lower() not in {'id', 'key', 'number', 'owner', 'repo', 'name', 'type', 'status'}
        }
    for p in nodes:
        for c in nodes:
            if p['id'] == c['id'] or p['toolkit'] != c['toolkit']:
                continue
            for f in sorted(out_nested[p['id']] & in_fields[c['id']]):
                edges.append({
                    'from': p['id'],
                    'to': c['id'],
                    'type': 'data_dependency',
                    'field': f,
                    'transformation': '',
                    'condition': '',
                    'certainty': 'inferred',
                    'source_mechanism': 'deterministic_schema_v2',
                    'evidence': f'Nested schema path {f} within toolkit {p["toolkit"]}',
                })
    return ActionGraph(
        nodes,
        edges,
        metadata={
            'compiler': 'deterministic_schema_v2',
            'model': 'none (deterministic_v2)',
            'catalog_fingerprint': ingest.catalog_fingerprint(nodes),
            'compilation_config': {'mode': 'deterministic_v2'},
        },
    )


def compile_with_savant(
    nodes: list[dict],
    output_dir: Path,
    run_id: str = 'compile-01',
    max_edges: int = 60,
    max_output_tokens: int = 30000,
    hard_timeout: int = 660,
    api_key: str | None = None,
) -> tuple[ActionGraph, dict]:
    """Offline global semantic compilation using Savant + deterministic graph assembly."""
    key = _resolve_api_key(api_key)
    transport = _load_transport()
    output_dir.mkdir(parents=True, exist_ok=True)
    transport.OUTPUT = output_dir

    compact_nodes = [
        {
            'id': n['id'],
            'toolkit': n['toolkit'],
            'method': n['method'],
            'path': n['path'],
            'description': n['description'],
            'input_schema': n['input_schema'],
            'output_schema': n['output_schema'],
        }
        for n in nodes
    ]
    prompt = (
        f"Return JSON only. You are a semantic action dependency compiler. Analyze the supplied {len(compact_nodes)} "
        "tool definitions across all services and emit up to "
        f"{max_edges} high-confidence semantic dependency edges in 'edges'.\n"
        "Cover: producer-consumer data dependencies, semantic identifier mappings (including bare IDs), "
        "cross-platform identity resolution, conditional & permission/state prerequisites, state transitions, "
        "verification actions, compensation/recovery actions, and alternative paths.\n"
        "Rules:\n"
        "1. Use ONLY exact tool IDs from the catalog.\n"
        "2. Do NOT emit false edges between similarly named identifiers of distinct resources.\n"
        "3. Mark relationships not explicitly guaranteed by documentation as certainty='uncertain' or 'inferred', "
        "and cite concrete schema fields or description text in 'evidence'.\n\n"
        f"CATALOG:\n{json.dumps(compact_nodes, separators=(',', ':'))}"
    )

    res = transport.invoke(run_id, prompt, COMPILER_PROPS, key, max_output_tokens, hard_timeout)
    edges = []
    if res.get('status') == 'completed' and res.get('output'):
        parsed = json.loads(res['output'])
        edges = parsed.get('edges', [])

    graph = ActionGraph(
        nodes,
        edges,
        metadata={
            'compiler': 'subq-savant-1.4',
            'model': 'subq-savant-1.4',
            'run_id': run_id,
            'catalog_fingerprint': ingest.catalog_fingerprint(nodes),
            'compilation_config': {'mode': 'savant', 'max_edges': max_edges, 'max_output_tokens': max_output_tokens},
            'usage': res.get('usage'),
            'elapsed_s': res.get('elapsed_s'),
            'status': res.get('status'),
        },
    )
    return graph, res


FOCUSED_PASSES = [
    (
        'intra_prereqs',
        "FOCUS: Emit up to 55 intra-toolkit producer-consumer data dependencies, bare/semantic ID mappings, "
        "conditional prerequisites, permission/state prerequisites, and alternative paths. "
        "Do NOT emit false edges between similarly named IDs of distinct resources.",
    ),
    (
        'cross_platform',
        "FOCUS: Emit up to 45 CROSS-PLATFORM relationships across distinct services (tk): "
        "1) Cross-platform identity resolution (e.g. email/user/account mappings across services). "
        "2) Cross-platform resource mappings & explicit transformations (e.g. PR branch/title -> issue_key). "
        "3) Account/tenant boundaries and user-supplied configuration mappings. "
        "4) Distinguish genuine data dependencies (cross_platform_identity / cross_platform_semantic) from "
        "orchestration ordering (cross_platform_workflow). "
        "Mark any link requiring undocumented org config as certainty='uncertain' with condition.",
    ),
    (
        'verify_recover',
        "FOCUS: Emit up to 45 verification (read-after-write check), compensation/recovery (rollback/delete/cancel/close), "
        "and state_transition edges across the catalog, citing exact tool IDs and schema/description evidence.",
    ),
]


def compile_focused_passes(
    nodes: list[dict],
    output_dir: Path,
    run_id: str = 'focused-01',
    passes: list[tuple[str, str]] | None = None,
    use_projection: bool = True,
    max_output_tokens: int = 30000,
    hard_timeout: int = 660,
) -> tuple[ActionGraph, dict]:
    """Global-context focused-output compilation: identical catalog prefix across passes for prompt caching."""
    key = _load_api_key()
    transport = _load_transport()
    output_dir.mkdir(parents=True, exist_ok=True)
    transport.OUTPUT = output_dir

    payload_items = ingest.project_catalog(nodes) if use_projection else [
        {
            'id': n['id'], 'tk': n['toolkit'], 'm': n['method'], 'p': n['path'],
            'desc': n['description'], 'in': n['input_schema'], 'out': n['output_schema'],
        }
        for n in nodes
    ]
    shared_prefix = (
        f"Return JSON only. You are Action Atlas, a semantic action dependency compiler analyzing {len(payload_items)} "
        "normalized tool signatures across multiple services.\n"
        "Rules: Use ONLY exact tool IDs from CATALOG. Cite concrete schema fields or description text in 'evidence'. "
        "Mark relationships not explicitly guaranteed by docs as certainty='uncertain' or 'inferred'.\n\n"
        f"CATALOG:\n{json.dumps(payload_items, separators=(',', ':'))}\n\n"
    )

    all_edges: list[dict] = []
    pass_stats: list[dict] = []
    tot_in, tot_cached, tot_out, tot_reas, tot_elapsed = 0, 0, 0, 0, 0.0

    for pname, directive in (passes or FOCUSED_PASSES):
        pid = f'{run_id}_{pname}'
        prompt = shared_prefix + directive
        res = transport.invoke(pid, prompt, COMPILER_PROPS, key, max_output_tokens, hard_timeout)
        u = res.get('usage') or {}
        in_tok = u.get('input_tokens', 0)
        cached_tok = (u.get('input_tokens_details') or {}).get('cached_tokens', 0)
        out_tok = u.get('output_tokens', 0)
        reas_tok = (u.get('output_tokens_details') or {}).get('reasoning_tokens', 0)
        tot_in += in_tok
        tot_cached += cached_tok
        tot_out += out_tok
        tot_reas += reas_tok
        tot_elapsed += res.get('elapsed_s', 0.0)

        pass_edges = []
        if res.get('status') == 'completed' and res.get('output'):
            try:
                pass_edges = json.loads(res['output']).get('edges', [])
                all_edges.extend(pass_edges)
            except Exception:
                pass
        pass_stats.append({
            'pass': pname, 'status': res.get('status'), 'finish_reason': res.get('finish_reason'),
            'input_tokens': in_tok, 'cached_tokens': cached_tok, 'output_tokens': out_tok,
            'reasoning_tokens': reas_tok, 'elapsed_s': res.get('elapsed_s'), 'raw_edges': len(pass_edges),
        })

    graph = ActionGraph(
        nodes,
        all_edges,
        metadata={
            'compiler': 'subq-savant-1.4-focused',
            'run_id': run_id,
            'use_projection': use_projection,
            'ingested_tools': len(nodes),
            'passes': pass_stats,
            'total_usage': {
                'input_tokens': tot_in, 'cached_tokens': tot_cached,
                'cache_hit_rate': round(tot_cached / tot_in, 3) if tot_in else 0.0,
                'output_tokens': tot_out, 'reasoning_tokens': tot_reas,
            },
            'elapsed_s': round(tot_elapsed, 3),
        },
    )
    connected = {e['from'] for e in graph.edges} | {e['to'] for e in graph.edges}
    graph.metadata['compiled_connected_tools'] = len(connected)
    graph.metadata['compilation_coverage'] = round(len(connected) / len(nodes), 4) if nodes else 0.0
    return graph, {'passes': pass_stats, 'metadata': graph.metadata}


TARGET_PRODUCER_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['from', 'type', 'field', 'transformation', 'certainty', 'evidence'],
    'properties': {
        'from': {'type': 'string'},
        'type': {'type': 'string', 'enum': sorted(VALID_EDGE_TYPES)},
        'field': {'type': 'string'},
        'transformation': {'type': 'string'},
        'certainty': {'type': 'string', 'enum': sorted(VALID_CERTAINTY)},
        'evidence': {'type': 'string'},
    },
}

TARGET_PREREQ_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['from', 'type', 'field', 'condition', 'certainty', 'evidence'],
    'properties': {
        'from': {'type': 'string'},
        'type': {'type': 'string', 'enum': sorted(VALID_EDGE_TYPES)},
        'field': {'type': 'string'},
        'condition': {'type': 'string'},
        'certainty': {'type': 'string', 'enum': sorted(VALID_CERTAINTY)},
        'evidence': {'type': 'string'},
    },
}

TARGET_VERIF_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['verifier_id', 'field', 'certainty', 'evidence'],
    'properties': {
        'verifier_id': {'type': 'string'},
        'field': {'type': 'string'},
        'certainty': {'type': 'string', 'enum': sorted(VALID_CERTAINTY)},
        'evidence': {'type': 'string'},
    },
}

TARGET_BATCH_PROPS = {
    'targets': {
        'type': 'array',
        'items': {
            'type': 'object',
            'additionalProperties': False,
            'required': [
                'target_id',
                'compatible_producers',
                'conditional_prerequisites',
                'verification_actions',
                'missing_evidence',
                'no_dependency_reason',
            ],
            'properties': {
                'target_id': {'type': 'string'},
                'compatible_producers': {'type': 'array', 'items': TARGET_PRODUCER_SCHEMA},
                'conditional_prerequisites': {'type': 'array', 'items': TARGET_PREREQ_SCHEMA},
                'verification_actions': {'type': 'array', 'items': TARGET_VERIF_SCHEMA},
                'missing_evidence': {'type': 'array', 'items': {'type': 'string'}},
                'no_dependency_reason': {'type': 'string'},
            },
        },
    },
}


def compile_targeted_batches(
    nodes: list[dict],
    target_ids: list[str],
    output_dir: Path,
    run_id: str = 'targeted-01',
    batch_size: int = 12,
    use_projection: bool = True,
    source_mechanism: str = 'savant_targeted',
    extra_context: str = '',
    max_output_tokens: int = 30000,
    hard_timeout: int = 660,
    api_key: str | None = None,
) -> tuple[ActionGraph, dict]:
    """Targeted global-context compilation: Savant sees full catalog but evaluates explicit target consumer batches."""
    key = _resolve_api_key(api_key)
    transport = _load_transport()
    output_dir.mkdir(parents=True, exist_ok=True)
    transport.OUTPUT = output_dir

    payload_items = ingest.project_catalog(nodes) if use_projection else [
        {
            'id': n['id'], 'tk': n['toolkit'], 'm': n['method'], 'p': n['path'],
            'desc': n['description'], 'in': n['input_schema'], 'out': n['output_schema'],
        }
        for n in nodes
    ]
    shared_prefix = (
        f"Return JSON only. You are Action Atlas, a semantic action dependency compiler analyzing {len(payload_items)} "
        "normalized tool signatures across multiple services.\n"
        "Rules: Use ONLY exact tool IDs from CATALOG. Cite concrete schema fields or description text in 'evidence'. "
        "Do NOT link similarly named IDs of distinct resources. Mark undocumented org mappings as certainty='uncertain'.\n\n"
        f"CATALOG:\n{json.dumps(payload_items, separators=(',', ':'))}\n\n"
    )
    if extra_context:
        shared_prefix += extra_context + "\n\n"

    all_edges: list[dict] = []
    target_reports: list[dict] = []
    batch_stats: list[dict] = []
    tot_in, tot_cached, tot_out, tot_reas, tot_elapsed = 0, 0, 0, 0, 0.0

    for b_idx in range(0, len(target_ids), batch_size):
        batch = target_ids[b_idx:b_idx + batch_size]
        bid = f'{run_id}_b{b_idx // batch_size}'
        prompt = (
            shared_prefix
            + f"ASSIGNED TARGET CONSUMER TOOLS ({len(batch)}): {json.dumps(batch)}\n"
            "For EVERY tool in ASSIGNED TARGET CONSUMER TOOLS, return one entry in 'targets' with:\n"
            "- compatible_producers: upstream tools (intra-toolkit and cross-platform) that produce required inputs or semantic IDs.\n"
            "- conditional_prerequisites: state/permission/lookup prerequisites (e.g. join before post, get transitions before transition).\n"
            "- verification_actions: downstream tools that verify this target's effect.\n"
            "- missing_evidence: any parameters/links whose source cannot be confirmed from CATALOG.\n"
            "- no_dependency_reason: explain if the target is standalone; otherwise empty string."
        )
        res = transport.invoke(bid, prompt, TARGET_BATCH_PROPS, key, max_output_tokens, hard_timeout)
        u = res.get('usage') or {}
        in_tok = u.get('input_tokens', 0)
        cached_tok = (u.get('input_tokens_details') or {}).get('cached_tokens', 0)
        out_tok = u.get('output_tokens', 0)
        reas_tok = (u.get('output_tokens_details') or {}).get('reasoning_tokens', 0)
        tot_in += in_tok
        tot_cached += cached_tok
        tot_out += out_tok
        tot_reas += reas_tok
        tot_elapsed += res.get('elapsed_s', 0.0)

        parsed_targets = []
        if res.get('status') == 'completed' and res.get('output'):
            try:
                parsed_targets = json.loads(res['output']).get('targets', [])
            except Exception:
                pass
        for tr in parsed_targets:
            tid = tr.get('target_id', '')
            target_reports.append(tr)
            for p in tr.get('compatible_producers', []):
                all_edges.append({**p, 'to': tid, 'condition': '', 'source_mechanism': source_mechanism})
            for p in tr.get('conditional_prerequisites', []):
                all_edges.append({**p, 'to': tid, 'transformation': '', 'source_mechanism': source_mechanism})
            for v in tr.get('verification_actions', []):
                all_edges.append({
                    'from': tid, 'to': v['verifier_id'], 'type': 'verification',
                    'field': v.get('field', ''), 'transformation': '', 'condition': '',
                    'certainty': v.get('certainty', 'inferred'), 'evidence': v.get('evidence', ''),
                    'source_mechanism': source_mechanism,
                })
        batch_stats.append({
            'batch': bid, 'targets_requested': len(batch), 'targets_returned': len(parsed_targets),
            'status': res.get('status'), 'finish_reason': res.get('finish_reason'),
            'input_tokens': in_tok, 'cached_tokens': cached_tok, 'output_tokens': out_tok,
            'reasoning_tokens': reas_tok, 'elapsed_s': res.get('elapsed_s'),
        })

    inspected = set(target_ids)
    graph = ActionGraph(nodes, all_edges, metadata={
        'compiler': source_mechanism,
        'run_id': run_id,
        'batches': batch_stats,
        'total_usage': {
            'input_tokens': tot_in, 'cached_tokens': tot_cached,
            'cache_hit_rate': round(tot_cached / tot_in, 3) if tot_in else 0.0,
            'output_tokens': tot_out, 'reasoning_tokens': tot_reas,
        },
        'elapsed_s': round(tot_elapsed, 3),
    })
    graph.metadata['coverage_ledger'] = graph.coverage_ledger(inspected_ids=inspected)
    return graph, {'batches': batch_stats, 'target_reports': target_reports, 'metadata': graph.metadata}


def compile_hybrid(
    nodes: list[dict],
    target_ids: list[str] | None,
    output_dir: Path,
    run_id: str = 'hybrid-01',
    batch_size: int = 12,
    api_key: str | None = None,
) -> tuple[ActionGraph, dict]:
    """Priority 3 Hybrid Compiler: deterministic schema edges + global Savant semantic refinement."""
    det_graph = compile_deterministic(nodes)
    if not target_ids:
        target_ids = [n['id'] for n in nodes[:max(batch_size, 24)]]
    det_pairs = [(e['from'], e['to'], e['field']) for e in det_graph.edges if e['to'] in set(target_ids)]
    extra_ctx = (
        f"DETERMINISTIC SCHEMA CANDIDATES ALREADY FOUND ({len(det_pairs)} sample): "
        f"{json.dumps(det_pairs[:30])}\n"
        "Focus on: 1) non-obvious cross-platform mappings, 2) bare/semantic ID mappings missed by exact field matching, "
        "3) conditional & permission prerequisites, and 4) verification actions."
    )
    sav_graph, stats = compile_targeted_batches(
        nodes, target_ids, output_dir, run_id=run_id, batch_size=batch_size,
        source_mechanism='savant_hybrid_refinement', extra_context=extra_ctx, api_key=api_key,
    )
    merged = ActionGraph(nodes, det_graph.edges + sav_graph.edges, metadata={
        'compiler': 'hybrid_deterministic_plus_savant',
        'model': 'subq-savant-1.4',
        'run_id': run_id,
        'catalog_fingerprint': ingest.catalog_fingerprint(nodes),
        'compilation_config': {'mode': 'hybrid', 'batch_size': batch_size, 'targets_assigned': len(target_ids)},
        'deterministic_edge_count': len(det_graph.edges),
        'savant_edge_count': len(sav_graph.edges),
        'total_usage': sav_graph.metadata['total_usage'],
        'elapsed_s': sav_graph.metadata['elapsed_s'],
    })
    merged.metadata['coverage_ledger'] = merged.coverage_ledger(inspected_ids=set(nodes[i]['id'] for i in range(len(nodes))))
    return merged, stats
