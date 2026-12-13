"""Online Dependency-Aware Workflow Planner with Objective Contracts, Typed Bindings, and Cycle Detection."""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Any

from graph import ActionGraph
import compiler
import ingest

STOPWORDS = {
    'the', 'and', 'for', 'with', 'that', 'this', 'from', 'into', 'then', 'when',
    'after', 'before', 'first', 'needed', 'using', 'via', 'all', 'are', 'has',
}
NOISY_SUBSTRINGS = (
    'testhelpers', '_admin_', 'addon', 'analytics', 'statuspage', 'billingalerts',
    'codespace', 'treasury', 'ephemeral', 'scheduled',
)
KNOWN_SERVICE_NAMES = {
    'stripe', 'pagerduty', 'twilio', 'github', 'jira', 'slack', 'zendesk',
    'linear', 'notion', 'salesforce', 'hubspot', 'datadog', 'asana', 'gitlab',
}
AMBIGUOUS_BARE_FIELDS = {'id', 'key', 'name', 'type', 'status', 'url'}
VALIDATED_TRANSFORMATIONS = {
    'passthrough',
    'extract_first_id',
    'data[].id -> charge',
    'sid -> AccountSid',
    'branch -> issue_key',
    'email -> account_id',
}


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r'[a-z0-9_]+', text.lower()) if len(t) > 2 and t not in STOPWORDS}


def _split_clauses(goal: str) -> list[str]:
    parts = re.split(r'[.;,\n]+|\b\d+\)\s*|\band\b|\bthen\b', goal, flags=re.IGNORECASE)
    return [p.strip() for p in parts if len(p.strip()) >= 6]


def build_objective_contract(
    graph: ActionGraph,
    goal: str,
    required_services: list[str] | None = None,
    expected_milestones: dict[str, list[str]] | None = None,
    expected_prereqs: list[list[list[str]]] | None = None,
    known_inputs: dict[str, Any] | None = None,
    org_config: dict[str, Any] | None = None,
    authorizations: dict[str, bool] | None = None,
) -> dict:
    """Construct an explicit ObjectiveContract before tool selection; never invent missing services."""
    all_toolkits = {n.get('toolkit', '').lower() for n in graph.nodes_by_id.values() if n.get('toolkit')}
    goal_l = (goal or '').lower()
    detected = sorted({
        svc for svc in (all_toolkits | KNOWN_SERVICE_NAMES)
        if re.search(rf'\b{re.escape(svc)}\b', goal_l)
    })
    req_svcs = sorted(set([s.lower() for s in (required_services or [])]) | set(detected))
    missing_svcs = sorted(s for s in req_svcs if s not in all_toolkits)

    return {
        'objective': goal,
        'required_services': req_svcs,
        'available_services': sorted(all_toolkits),
        'missing_services': missing_svcs,
        'required_milestones': expected_milestones,
        'mandatory_prereqs': expected_prereqs,
        'known_inputs': dict(known_inputs or {}),
        'org_config': dict(org_config or {}),
        'authorizations': dict(authorizations or {}),
        'contract_verified': bool(expected_milestones),
    }


def propose_user_contract(
    graph: ActionGraph,
    goal: str,
    known_inputs: dict[str, Any] | None = None,
    org_config: dict[str, Any] | None = None,
    authorizations: dict[str, bool] | None = None,
) -> dict:
    """Propose an editable, user-confirmable objective contract from goal clauses (never derived from final plan)."""
    base = build_objective_contract(graph, goal, known_inputs=known_inputs, org_config=org_config, authorizations=authorizations)
    all_toolkits = {n.get('toolkit', '').lower() for n in graph.nodes_by_id.values() if n.get('toolkit')}
    clauses = _split_clauses(goal) or ([goal.strip()] if goal.strip() else [])
    proposed_milestones: dict[str, list[str]] = {}
    proposed_req_inputs: set[str] = set()
    conditional_reqs: list[str] = []
    auth_reqs: set[str] = set()

    if not base['missing_services']:
        for idx, clause in enumerate(clauses):
            cl_l = clause.lower()
            cl_toks = _tokenize(cl_l)
            if not cl_toks:
                continue
            mentioned = [tk for tk in all_toolkits if re.search(rf'\b{re.escape(tk)}\b', cl_l)]
            target_tks = set(mentioned) if mentioned else (set(base['required_services']) or all_toolkits)
            scored = []
            for nid, node in graph.nodes_by_id.items():
                tk = (node.get('toolkit') or '').lower()
                if tk not in target_tks:
                    continue
                nid_l = nid.lower()
                desc_l = (node.get('description') or '').lower()
                hits = sum(4.0 for t in cl_toks if t in nid_l) + sum(1.2 for t in cl_toks if t in desc_l)
                if hits <= 2.0:
                    continue
                if any(ns in nid_l for ns in NOISY_SUBSTRINGS):
                    hits -= 6.0
                scored.append((hits - len(nid) * 0.03, nid))
            scored.sort(key=lambda x: (-x[0], x[1]))
            cands = [nid for _, nid in scored[:3]]
            if cands:
                ms_key = f"clause_{idx + 1}_{re.sub(r'[^a-z0-9]+', '_', cl_l)[:24].strip('_')}"
                proposed_milestones[ms_key] = cands
                top_node = graph.nodes_by_id[cands[0]]
                proposed_req_inputs |= set(((top_node.get('input_schema') or {}).get('required') or []))
                for e in graph.prerequisites_for(cands[0]):
                    if e['type'] in {'conditional_prerequisite', 'permission_state_prerequisite'}:
                        conditional_reqs.append(f"{e['from']} -> {cands[0]} ({e['type']})")
                nid_l = cands[0].lower()
                tk_l = (top_node.get('toolkit') or '').lower()
                if 'refund' in nid_l:
                    auth_reqs.add('refund_approval')
                elif 'twilio' in tk_l and 'create' in nid_l:
                    auth_reqs.add('customer_notification_approval')
                elif any(k in nid_l for k in ('delete', 'close', 'merge')):
                    auth_reqs.add('mutation_approval')

    return {
        **base,
        'proposed_milestones': proposed_milestones,
        'proposed_required_inputs': sorted(proposed_req_inputs),
        'proposed_prereqs': [],
        'conditional_requirements': sorted(set(conditional_reqs)),
        'authorization_requirements': sorted(auth_reqs),
        'contract_provenance': 'proposed_from_goal_clauses',
    }


def resolve_goal_offline(
    graph: ActionGraph,
    goal: str,
    max_seed_tools: int = 16,
    contract: dict | None = None,
    ranking_bonus: float = 1.5,
) -> list[str]:
    """Zero-token clause-based goal resolver; refuses to substitute unrelated toolkits when required services are missing."""
    c = contract or build_objective_contract(graph, goal)
    if c['missing_services']:
        return []

    all_toolkits = {n.get('toolkit', '').lower() for n in graph.nodes_by_id.values() if n.get('toolkit')}
    semantic_nodes = {
        e['from'] for e in graph.edges
        if e.get('source_mechanism') != 'deterministic_schema' and graph.is_executable_edge(e)
    } | {
        e['to'] for e in graph.edges
        if e.get('source_mechanism') != 'deterministic_schema' and graph.is_executable_edge(e)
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
        mentioned_in_clause = [tk for tk in all_toolkits if re.search(rf'\b{re.escape(tk)}\b', cl_l)]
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

            id_hits = sum(1 for tok in cl_toks if tok in nid_l or tok in path_l)
            desc_hits = sum(1 for tok in cl_toks if tok in desc_l)
            if id_hits == 0 and desc_hits == 0:
                continue
            score = id_hits * 4.0 + desc_hits * 1.2
            if not want_noisy and any(ns in nid_l for ns in NOISY_SUBSTRINGS):
                score -= 6.0
            if nid in semantic_nodes and ranking_bonus:
                score += ranking_bonus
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
    api_key: str | None = None,
    contract: dict | None = None,
) -> tuple[list[str], dict]:
    """Mode B: Compact graph-index Savant goal resolver (~10-15K tokens), using live API credentials."""
    c = contract or build_objective_contract(graph, goal)
    if c['missing_services']:
        return [], {'status': 'blocked', 'error': f"Unavailable services: {', '.join(c['missing_services'])}"}

    key = (api_key or '').strip() or compiler._load_api_key()
    transport = compiler._load_transport()
    output_dir.mkdir(parents=True, exist_ok=True)
    transport.OUTPUT = output_dir

    all_toolkits = {n.get('toolkit', '').lower() for n in graph.nodes_by_id.values() if n.get('toolkit')}
    mentioned = set(c['required_services']) & all_toolkits if c['required_services'] else all_toolkits
    if not mentioned:
        mentioned = all_toolkits
    goal_toks = _tokenize(goal)

    semantic_nodes = {
        e['from'] for e in graph.edges
        if e.get('source_mechanism') != 'deterministic_schema' and graph.is_executable_edge(e)
    } | {
        e['to'] for e in graph.edges
        if e.get('source_mechanism') != 'deterministic_schema' and graph.is_executable_edge(e)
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


def _detect_cycle(deps: dict[str, set[str]], nodes: list[str]) -> list[str]:
    """Return a cycle path if one exists in deps, else []."""
    state: dict[str, int] = {}
    parent: dict[str, str] = {}

    def dfs(u: str) -> list[str] | None:
        state[u] = 1
        for v in sorted(deps.get(u, ())):
            if v not in deps:
                continue
            if state.get(v, 0) == 1:
                cyc = [v, u]
                cur = u
                while cur != v and cur in parent:
                    cur = parent[cur]
                    cyc.append(cur)
                return list(reversed(cyc))
            if state.get(v, 0) == 0:
                parent[v] = u
                found = dfs(v)
                if found:
                    return found
        state[u] = 2
        return None

    for n in nodes:
        if state.get(n, 0) == 0:
            res = dfs(n)
            if res:
                return res
    return []


def _resolve_step_bindings(
    graph: ActionGraph,
    nid: str,
    executed_steps: list[str],
    known_inputs: dict[str, Any],
    org_config: dict[str, Any],
    authorizations: dict[str, bool],
    selection_rules: dict[str, str] | None = None,
) -> list[dict]:
    """Classify every required parameter with typed provenance and explicit array-selection guards."""
    node = graph.nodes_by_id[nid]
    tk = node.get('toolkit')
    req = (node.get('input_schema') or {}).get('required') or []
    in_props = (node.get('input_schema') or {}).get('properties') or {}
    executed_set = set(executed_steps)
    sel_rules = dict(selection_rules or {})

    bindings: list[dict] = []
    for param in req:
        expected_type = (in_props.get(param) or {}).get('type', 'any') if isinstance(in_props.get(param), dict) else 'any'
        if param in known_inputs:
            bindings.append({
                'parameter': param, 'expected_type': expected_type,
                'classification': 'user_literal', 'source': 'known_inputs', 'resolved': True,
            })
            continue
        if param in org_config:
            bindings.append({
                'parameter': param, 'expected_type': expected_type,
                'classification': 'org_config', 'source': 'org_config', 'resolved': True,
            })
            continue

        # Check explicit executable edges first
        matching_edges = [
            e for e in graph.prerequisites_for(nid)
            if e['from'] in executed_set and (e.get('field') or '').split('->')[-1] == param
        ]
        resolved_edge = None
        unsupported_reason = None
        for e in matching_edges:
            if not graph.is_executable_edge(e):
                unsupported_reason = f"Uncertain/unverified edge from {e['from']} ({e.get('epistemic_status')})"
                continue
            trans = (e.get('transformation') or '').strip()
            if trans and trans not in VALIDATED_TRANSFORMATIONS:
                unsupported_reason = f"Unvalidated transformation '{trans}' from {e['from']}"
                continue
            resolved_edge = e
            break

        if resolved_edge:
            trans = (resolved_edge.get('transformation') or '').strip()
            src_paths = ingest.extract_nested_schema_paths((graph.nodes_by_id.get(resolved_edge['from']) or {}).get('output_schema') or {})
            src_has_array = any(sp['is_array'] for sp in src_paths)
            if (trans == 'extract_first_id' or src_has_array and '[]' in (resolved_edge.get('field') or '')) and param not in sel_rules:
                bindings.append({
                    'parameter': param,
                    'expected_type': expected_type,
                    'classification': 'unsupported_binding',
                    'source': f"Ambiguous array selection from {resolved_edge['from']}: requires explicit selection_rule",
                    'resolved': False,
                })
                continue
            bindings.append({
                'parameter': param,
                'expected_type': expected_type,
                'classification': 'verified_transformation' if (trans and trans != 'passthrough') else 'previous_step_output',
                'source': resolved_edge['from'],
                'edge_type': resolved_edge['type'],
                'transformation': trans,
                'resolved': True,
            })
            continue

        # Same-toolkit exact non-ambiguous output field match
        same_tk_producer = None
        for prev_id in executed_steps:
            pnode = graph.nodes_by_id.get(prev_id)
            if not pnode or pnode.get('toolkit') != tk:
                continue
            out_props = ((pnode.get('output_schema') or {}).get('properties') or {})
            if param not in AMBIGUOUS_BARE_FIELDS and param in out_props:
                out_type = (out_props[param] or {}).get('type', 'any') if isinstance(out_props[param], dict) else 'any'
                if expected_type == 'any' or out_type == 'any' or expected_type == out_type:
                    same_tk_producer = prev_id
                    break
                else:
                    unsupported_reason = f"Type mismatch: {prev_id}.{param} ({out_type}) != {expected_type}"

        if same_tk_producer:
            bindings.append({
                'parameter': param, 'expected_type': expected_type,
                'classification': 'previous_step_output', 'source': same_tk_producer, 'resolved': True,
            })
            continue

        # Check if bare ID or cross-service name collision exists without an explicit edge
        if not unsupported_reason and param in AMBIGUOUS_BARE_FIELDS:
            for prev_id in executed_steps:
                pnode = graph.nodes_by_id.get(prev_id)
                out_props = ((pnode.get('output_schema') or {}).get('properties') or {}) if pnode else {}
                if param in out_props:
                    unsupported_reason = f"Ambiguous bare field '{param}' from {prev_id} requires explicit edge"
                    break

        bindings.append({
            'parameter': param,
            'expected_type': expected_type,
            'classification': 'unsupported_binding' if unsupported_reason else 'missing_input',
            'source': unsupported_reason or 'unresolved',
            'resolved': False,
        })

    # Check authorization requirements for consequential mutations
    nid_l = nid.lower()
    if any(k in nid_l for k in ('refund', 'delete', 'close', 'merge')) or ('twilio' in (tk or '') and 'create' in nid_l):
        auth_key = 'refund_approval' if 'refund' in nid_l else ('customer_notification_approval' if 'twilio' in (tk or '') else 'mutation_approval')
        if auth_key in authorizations:
            bindings.append({
                'parameter': auth_key,
                'expected_type': 'boolean',
                'classification': 'explicit_authorization',
                'source': f'authorizations.{auth_key}',
                'resolved': bool(authorizations[auth_key]),
            })
    return bindings


def plan_workflow(
    graph: ActionGraph,
    goal: str,
    known_inputs: dict[str, Any] | None = None,
    max_seed_tools: int = 16,
    seed_override: list[str] | None = None,
    org_config: dict[str, Any] | None = None,
    authorizations: dict[str, bool] | None = None,
    required_services: list[str] | None = None,
    expected_milestones: dict[str, list[str]] | None = None,
    expected_prereqs: list[list[list[str]]] | None = None,
    mode: str = 'offline',
    ranking_bonus: float = 1.5,
    selection_rules: dict[str, str] | None = None,
) -> dict:
    """Deterministic ActionGraph closure, producer selection, cycle-safe DAG ordering, and typed binding resolution."""
    known = dict(known_inputs or {})
    org_cfg = dict(org_config or {})
    auths = dict(authorizations or {})
    contract = build_objective_contract(
        graph, goal,
        required_services=required_services,
        expected_milestones=expected_milestones,
        expected_prereqs=expected_prereqs,
        known_inputs=known,
        org_config=org_cfg,
        authorizations=auths,
    )

    if contract['missing_services']:
        return {
            'mode': mode,
            'goal': goal,
            'objective_contract': contract,
            'contract_status': 'UNAVAILABLE_SERVICES',
            'missing_services': contract['missing_services'],
            'seed_tools': [],
            'prerequisites_added': [],
            'reused_semantic_edges': [],
            'reused_deterministic_edges': [],
            'ordered_steps': [],
            'steps_detail': [],
            'missing_inputs': [],
            'unsupported_bindings': [],
            'dag_valid': True,
            'cycle_detected': [],
            'subgraph_size': {'nodes': 0, 'edges': 0},
        }

    seed_ids = (
        [s for s in seed_override if s in graph.nodes_by_id]
        if seed_override is not None
        else resolve_goal_offline(graph, goal, max_seed_tools=max_seed_tools, contract=contract, ranking_bonus=ranking_bonus)
    )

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
            if e['from'] == tid and graph.is_executable_edge(e) and e['field']:
                fs.add(e['field'].split('->')[-1])
        return fs

    covered_fields = set(known.keys()) | set(org_cfg.keys())
    for pid in plan_ids:
        covered_fields |= _produced_by(pid)

    for sid in list(seed_ids):
        req_set = set(((graph.nodes_by_id[sid].get('input_schema') or {}).get('required') or []))
        for e in graph.prerequisites_for(sid):
            if not graph.is_executable_edge(e):
                continue
            is_state_gate = e['type'] in {'conditional_prerequisite', 'permission_state_prerequisite'}
            field = (e.get('field') or '').split('->')[-1]
            is_required_input = (not field) or (field in req_set)
            if is_state_gate or (
                e['type'] in {'data_dependency', 'semantic_id_mapping', 'cross_platform_identity', 'cross_platform_semantic'}
                and is_required_input
                and field not in covered_fields
            ):
                if e['from'] not in plan_ids:
                    plan_ids.append(e['from'])
                    prereqs_added.append(e)
                    covered_fields |= _produced_by(e['from'])
        if want_verify:
            for e in graph.verifiers_for(sid):
                if graph.is_executable_edge(e) and e['to'] not in plan_ids:
                    plan_ids.append(e['to'])
        if want_compensate:
            for e in graph.compensations_for(sid):
                if graph.is_executable_edge(e) and e['to'] not in plan_ids:
                    plan_ids.append(e['to'])

    # Build DAG dependencies over final plan_ids (executable edges only)
    plan_set = set(plan_ids)
    deps: dict[str, set[str]] = {nid: set() for nid in plan_ids}
    used_edges: list[dict] = []
    for e in graph.edges:
        if e['from'] in plan_set and e['to'] in plan_set and graph.is_executable_edge(e):
            used_edges.append(e)
            if e['type'] in {'conditional_prerequisite', 'permission_state_prerequisite', 'verification', 'compensation'}:
                deps[e['to']].add(e['from'])
            elif e['type'] in {'data_dependency', 'semantic_id_mapping', 'cross_platform_identity', 'cross_platform_semantic'}:
                req_to = set(((graph.nodes_by_id[e['to']].get('input_schema') or {}).get('required') or []))
                fld = (e.get('field') or '').split('->')[-1]
                if not fld or fld in req_to:
                    deps[e['to']].add(e['from'])

    ordered: list[str] = []
    remaining = list(plan_ids)
    cycle_detected: list[str] = []
    while remaining:
        progressed = False
        for nid in list(remaining):
            if not (deps[nid] - set(ordered)):
                ordered.append(nid)
                remaining.remove(nid)
                progressed = True
        if not progressed:
            cycle_detected = _detect_cycle(deps, remaining) or list(remaining)
            break

    dag_valid = len(cycle_detected) == 0
    steps_detail: list[dict] = []
    missing_inputs: list[dict] = []
    unsupported_bindings: list[dict] = []

    if dag_valid:
        executed_so_far: list[str] = []
        for nid in ordered:
            node = graph.nodes_by_id[nid]
            req = (node.get('input_schema') or {}).get('required') or []
            bindings = _resolve_step_bindings(graph, nid, executed_so_far, known, org_cfg, auths, selection_rules=selection_rules)
            step_missing = [b['parameter'] for b in bindings if not b['resolved'] and b['classification'] == 'missing_input']
            step_unsupported = [b for b in bindings if not b['resolved'] and b['classification'] == 'unsupported_binding']
            for m in step_missing:
                missing_inputs.append({'tool': nid, 'parameter': m})
            for u in step_unsupported:
                unsupported_bindings.append({'tool': nid, 'parameter': u['parameter'], 'reason': u['source']})
            executed_so_far.append(nid)
            steps_detail.append({
                'tool_id': nid,
                'toolkit': node.get('toolkit'),
                'method': node.get('method'),
                'path': node.get('path'),
                'required_inputs': req,
                'bindings': bindings,
                'missing_inputs': step_missing,
            })

    reused_sem = [e for e in used_edges if e.get('source_mechanism') != 'deterministic_schema']
    reused_det = [e for e in used_edges if e.get('source_mechanism') == 'deterministic_schema']

    return {
        'mode': mode,
        'goal': goal,
        'objective_contract': contract,
        'contract_status': 'CYCLE_DETECTED' if not dag_valid else 'READY',
        'missing_services': [],
        'seed_tools': seed_ids,
        'prerequisites_added': [
            {'from': e['from'], 'to': e['to'], 'type': e['type'], 'field': e['field'], 'certainty': e['certainty'], 'epistemic_status': e.get('epistemic_status')}
            for e in prereqs_added
        ],
        'reused_semantic_edges': reused_sem,
        'reused_deterministic_edges': reused_det,
        'ordered_steps': ordered,
        'steps_detail': steps_detail,
        'missing_inputs': missing_inputs,
        'unsupported_bindings': unsupported_bindings,
        'dag_valid': dag_valid,
        'cycle_detected': cycle_detected,
        'subgraph_size': {'nodes': len(selected_ids), 'edges': len(sub_edges)},
    }
