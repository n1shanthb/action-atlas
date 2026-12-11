"""Online Dependency-Aware Workflow Planner (separated from offline compilation).

Supports:
  - Mode A (0-token): Clause-based semantic goal resolver + ActionGraph closure/ordering
  - Mode B (Compact Savant): Compact graph-index Savant seed resolver + ActionGraph closure/ordering
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Any

from graph import ActionGraph
import compiler

STOPWORDS = {
    'the', 'and', 'for', 'with', 'that', 'this', 'from', 'into', 'then', 'when',
    'after', 'before', 'first', 'needed', 'using', 'via', 'all', 'are', 'has',
}
NOISY_SUBSTRINGS = ('testhelpers', '_admin_', 'addon', 'analytics', 'statuspage', 'billingalerts', 'codespace', 'treasury', 'ephemeral', 'scheduled')


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r'[a-z0-9_]+', text.lower()) if len(t) > 2 and t not in STOPWORDS}


def _split_clauses(goal: str) -> list[str]:
    parts = re.split(r'[.;\n]+|\b\d+\)\s*|\band\b|\bthen\b', goal, flags=re.IGNORECASE)
    return [p.strip() for p in parts if len(p.strip()) >= 6]


def resolve_goal_offline(graph: ActionGraph, goal: str, max_seed_tools: int = 16) -> list[str]:
    """Zero-token clause-based goal resolver using tool signatures and compiled graph connectivity."""
    all_toolkits = {n.get('toolkit', '').lower() for n in graph.nodes_by_id.values() if n.get('toolkit')}
    semantic_nodes = {e['from'] for e in graph.edges if e.get('source_mechanism') != 'deterministic_schema'} | {
        e['to'] for e in graph.edges if e.get('source_mechanism') != 'deterministic_schema'
    }
    want_noisy = any(w in goal.lower() for w in NOISY_SUBSTRINGS)
    clauses = _split_clauses(goal) or [goal]

    selected: list[str] = []
    seen: set[str] = set()
    active_tk: str | None = None

    for clause in clauses:
        cl_l = clause.lower()
        cl_toks = _tokenize(cl_l)
        if not cl_toks:
            continue
        mentioned_in_clause = [tk for tk in all_toolkits if tk in cl_l]
        if len(mentioned_in_clause) == 1:
            active_tk = mentioned_in_clause[0]
        target_tks = set(mentioned_in_clause) if mentioned_in_clause else ({active_tk} if active_tk else all_toolkits)

        best: list[tuple[float, str]] = []
        for nid, node in graph.nodes_by_id.items():
            tk = (node.get('toolkit') or '').lower()
            if tk not in target_tks:
                continue
            nid_l = nid.lower()
            desc_l = (node.get('description') or '').lower()
            path_l = (node.get('path') or '').lower()

            # Strong weight for exact token match in tool ID / path, softer for description
            id_hits = sum(1 for tok in cl_toks if tok in nid_l or tok in path_l)
            desc_hits = sum(1 for tok in cl_toks if tok in desc_l)
            if id_hits == 0 and desc_hits == 0:
                continue
            score = id_hits * 4.0 + desc_hits * 1.2
            if not want_noisy and any(ns in nid_l for ns in NOISY_SUBSTRINGS):
                score -= 6.0
            if nid in semantic_nodes:
                score += 1.5
            # Slight preference for concise, canonical endpoints over ultra-specific sub-resources
            score -= len(nid) * 0.03
            best.append((score, nid))

        best.sort(key=lambda x: (-x[0], x[1]))
        if best and best[0][0] > 2.0:
            top_id = best[0][1]
            if top_id not in seen:
                selected.append(top_id)
                seen.add(top_id)
                if len(selected) >= max_seed_tools:
                    break
    return selected


def resolve_goal_with_savant(
    graph: ActionGraph,
    goal: str,
    output_dir: Path,
    run_id: str,
    max_index_tools: int = 380,
) -> tuple[list[str], dict]:
    """Mode B: Compact graph-index Savant goal resolver (~10-15K tokens), followed by deterministic ActionGraph planning."""
    key = compiler._load_api_key()
    transport = compiler._load_transport()
    output_dir.mkdir(parents=True, exist_ok=True)
    transport.OUTPUT = output_dir

    all_toolkits = {n.get('toolkit', '').lower() for n in graph.nodes_by_id.values() if n.get('toolkit')}
    mentioned = {tk for tk in all_toolkits if tk in goal.lower()} or all_toolkits
    goal_toks = _tokenize(goal)

    # Build compact index over mentioned toolkits, prioritizing tools relevant to goal + semantic graph nodes
    semantic_nodes = {e['from'] for e in graph.edges if e.get('source_mechanism') != 'deterministic_schema'} | {
        e['to'] for e in graph.edges if e.get('source_mechanism') != 'deterministic_schema'
    }
    scored = []
    for nid, n in graph.nodes_by_id.items():
        tk = (n.get('toolkit') or '').lower()
        if tk not in mentioned:
            continue
        nid_l = nid.lower()
        desc_l = (n.get('description') or '').lower()
        sc = sum(3 for tok in goal_toks if tok in nid_l) + sum(1 for tok in goal_toks if tok in desc_l)
        if nid in semantic_nodes:
            sc += 2
        if any(ns in nid_l for ns in NOISY_SUBSTRINGS):
            sc -= 3
        scored.append((sc, tk, nid, n))
    scored.sort(key=lambda x: (-x[0], x[2]))

    per_tk = max(30, max_index_tools // max(1, len(mentioned)))
    tk_counts: dict[str, int] = {}
    compact_index = []
    for _, tk, nid, n in scored:
        if tk_counts.get(tk, 0) >= per_tk:
            continue
        tk_counts[tk] = tk_counts.get(tk, 0) + 1
        compact_index.append({'id': nid, 'tk': tk, 'desc': (n.get('description') or '')[:60]})

    props = {
        'target_tools': {'type': 'array', 'items': {'type': 'string'}},
        'rationale': {'type': 'string'},
    }
    prompt = (
        f"Return JSON only. From the {len(compact_index)} compact tool signatures below, select the exact "
        "'target_tools' needed to accomplish the GOAL (including lookup, mutation, and verification tools). "
        "Use ONLY exact 'id' strings from INDEX.\n\n"
        f"GOAL:\n{goal}\n\nINDEX:\n{json.dumps(compact_index, separators=(',', ':'))}"
    )
    res = transport.invoke(run_id, prompt, props, key, 10000, 300)
    seeds = []
    if res.get('status') == 'completed' and res.get('output'):
        raw_seeds = json.loads(res['output']).get('target_tools', [])
        seeds = [s for s in raw_seeds if s in graph.nodes_by_id]
    return seeds, res


def plan_workflow(
    graph: ActionGraph,
    goal: str,
    known_inputs: dict[str, Any] | None = None,
    max_seed_tools: int = 16,
    seed_override: list[str] | None = None,
) -> dict:
    """Deterministic ActionGraph closure, producer selection, prerequisite ordering, and missing-input detection."""
    known = set((known_inputs or {}).keys())
    seed_ids = [s for s in seed_override if s in graph.nodes_by_id] if seed_override is not None else resolve_goal_offline(graph, goal, max_seed_tools=max_seed_tools)

    sub_nodes, sub_edges = graph.closure(seed_ids, max_hops=1)
    selected_ids = {n['id'] for n in sub_nodes}

    want_verify = any(w in goal.lower() for w in ('verify', 'confirm', 'check', 'ensure', 'history', 'delivery'))
    want_compensate = any(w in goal.lower() for w in ('rollback', 'compensate', 'revert', 'delete', 'undo', 'cancel'))

    plan_ids: list[str] = list(seed_ids)
    prereqs_added: list[dict] = []

    def _produced_by(tid: str) -> set[str]:
        n = graph.nodes_by_id[tid]
        fs = set(((n.get('output_schema') or {}).get('properties') or {}).keys())
        for e in graph.edges:
            if e['from'] == tid and e['field']:
                fs.add(e['field'].split('->')[-1])
        return fs

    covered_fields = set(known)
    for pid in plan_ids:
        covered_fields |= _produced_by(pid)

    for sid in list(seed_ids):
        req_set = set(((graph.nodes_by_id[sid].get('input_schema') or {}).get('required') or []))
        for e in graph.prerequisites_for(sid):
            is_state_gate = e['type'] in {'conditional_prerequisite', 'permission_state_prerequisite'}
            field = (e.get('field') or '').split('->')[-1]
            is_required_input = (not field) or (field in req_set)
            if is_state_gate or (e['type'] in {'data_dependency', 'semantic_id_mapping', 'cross_platform_identity', 'cross_platform_semantic'} and is_required_input and field not in covered_fields):
                if e['from'] not in plan_ids:
                    plan_ids.append(e['from'])
                    prereqs_added.append(e)
                    covered_fields |= _produced_by(e['from'])
        if want_verify:
            for e in graph.verifiers_for(sid):
                if e['to'] not in plan_ids:
                    plan_ids.append(e['to'])
        if want_compensate:
            for e in graph.compensations_for(sid):
                if e['to'] not in plan_ids:
                    plan_ids.append(e['to'])

    # Recompute sub_edges over final plan_ids so newly added prereqs/verifiers are ordered too
    plan_set = set(plan_ids)
    deps: dict[str, set[str]] = {nid: set() for nid in plan_ids}
    for e in graph.edges:
        if e['from'] in plan_set and e['to'] in plan_set:
            if e['type'] in {'conditional_prerequisite', 'permission_state_prerequisite', 'verification', 'compensation'}:
                deps[e['to']].add(e['from'])
            elif e['type'] in {'data_dependency', 'semantic_id_mapping'}:
                req_to = set(((graph.nodes_by_id[e['to']].get('input_schema') or {}).get('required') or []))
                fld = (e.get('field') or '').split('->')[-1]
                if not fld or fld in req_to:
                    deps[e['to']].add(e['from'])

    ordered: list[str] = []
    remaining = list(plan_ids)
    while remaining:
        progressed = False
        for nid in list(remaining):
            if not (deps[nid] - set(ordered)):
                ordered.append(nid)
                remaining.remove(nid)
                progressed = True
        if not progressed:
            ordered.append(remaining.pop(0))

    produced_fields: set[str] = set()
    steps_detail: list[dict] = []
    missing_inputs: list[dict] = []

    for nid in ordered:
        node = graph.nodes_by_id[nid]
        req = (node.get('input_schema') or {}).get('required') or []
        out_props = set(((node.get('output_schema') or {}).get('properties') or {}).keys())
        step_missing = []
        for r in req:
            if r not in known and r not in produced_fields:
                step_missing.append(r)
                missing_inputs.append({'tool': nid, 'parameter': r})
        produced_fields |= out_props
        for e in graph.edges:
            if e['from'] == nid and e['field']:
                produced_fields.add(e['field'].split('->')[-1])
        steps_detail.append({
            'tool_id': nid,
            'toolkit': node.get('toolkit'),
            'method': node.get('method'),
            'path': node.get('path'),
            'required_inputs': req,
            'missing_inputs': step_missing,
        })

    return {
        'goal': goal,
        'seed_tools': seed_ids,
        'prerequisites_added': [{'from': e['from'], 'to': e['to'], 'type': e['type'], 'field': e['field'], 'certainty': e['certainty']} for e in prereqs_added],
        'ordered_steps': ordered,
        'steps_detail': steps_detail,
        'missing_inputs': missing_inputs,
        'subgraph_size': {'nodes': len(selected_ids), 'edges': len(sub_edges)},
    }
