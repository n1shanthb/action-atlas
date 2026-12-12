"""Flagship Validation Suite (<= 12 Live Calls):
  - Production compiler/planner integration (Ablations A, B, C, D)
  - 3 independently evaluated multi-service objectives + 1 unseen graph-reuse objective
  - Strong high-budget (~150K-220K) 2-round adaptive, service-aware, dependency-expanded retrieval
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ATLAS_DIR = ROOT.parent.parent / 'action_atlas'
sys.path.insert(0, str(ATLAS_DIR))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / 'action_atlas'))

import compiler
import planner
import sandbox
from graph import ActionGraph
import run_action_atlas as v1
import semantic_audit


def service_aware_dep_retrieve(
    nodes: list[dict],
    det_graph: ActionGraph,
    queries: list[str],
    budget_bytes: int,
    existing_ids: set[str] | None = None,
) -> list[dict]:
    """Strong retrieval: service-aware allocation + BM25 + 1-hop deterministic dependency expansion."""
    all_toolkits = sorted({n.get('toolkit', '').lower() for n in nodes if n.get('toolkit')})
    q_text = ' '.join(queries).lower()
    mentioned = [tk for tk in all_toolkits if tk in q_text] or all_toolkits
    q_toks = {t for t in re.findall(r'[a-z0-9_]+', q_text) if len(t) > 2}

    by_tk: dict[str, list[tuple[int, str, dict]]] = {tk: [] for tk in mentioned}
    for n in nodes:
        tk = (n.get('toolkit') or '').lower()
        if tk not in by_tk:
            continue
        nid_l = n['id'].lower()
        text = f"{nid_l} {n.get('name', '').lower()} {n.get('description', '').lower()}"
        in_keys = ' '.join(((n.get('input_schema') or {}).get('properties') or {}).keys()).lower()
        sc = sum(4 for tok in q_toks if tok in nid_l) + sum(1 for tok in q_toks if tok in text or tok in in_keys)
        by_tk[tk].append((sc, n['id'], n))

    for tk in by_tk:
        by_tk[tk].sort(key=lambda x: (-x[0], x[1]))

    selected = [n for n in nodes if existing_ids and n['id'] in existing_ids]
    seen = set(existing_ids or ())
    used = len(json.dumps(selected, separators=(',', ':')).encode('utf-8'))

    # Round-robin across mentioned services so no service is starved, plus 1-hop det_graph expansion
    per_tk_budget = max(25000, (budget_bytes - used) // max(1, len(mentioned)))
    for tk in mentioned:
        tk_used = 0
        for _, nid, n in by_tk[tk]:
            if nid in seen:
                continue
            sz = len(json.dumps(n, separators=(',', ':')).encode('utf-8')) + 1
            if used + sz > budget_bytes or tk_used + sz > per_tk_budget * 1.25:
                continue
            selected.append(n)
            seen.add(nid)
            used += sz
            tk_used += sz
            # 1-hop dependency expansion from det_graph
            for e in det_graph.edges:
                if e['to'] == nid or e['from'] == nid:
                    nb = e['from'] if e['to'] == nid else e['to']
                    if nb not in seen and nb in det_graph.nodes_by_id:
                        nb_node = det_graph.nodes_by_id[nb]
                        nsz = len(json.dumps(nb_node, separators=(',', ':')).encode('utf-8')) + 1
                        if used + nsz <= budget_bytes:
                            selected.append(nb_node)
                            seen.add(nb)
                            used += nsz
    return selected


def evaluate_plan(obj: dict, steps: list[str], graph: ActionGraph) -> dict:
    node_ids = set(graph.nodes_by_id.keys())
    valid_steps = [s for s in steps if s in node_ids]
    step_set = set(valid_steps)

    milestones_hit = {k: bool(step_set & set(v)) for k, v in obj['milestones'].items()}
    pos = {tid: i for i, tid in enumerate(valid_steps)}
    prereq_hits = 0
    for srcs, dsts in obj['prereq_pairs']:
        ok = any(s in pos and d in pos and pos[s] < pos[d] for s in srcs for d in dsts)
        if ok:
            prereq_hits += 1

    sim = sandbox.simulate_plan(
        graph,
        valid_steps,
        initial_context={'email': 'user@acme.com', 'Text': 'alert'},
        expected_milestones=obj['milestones'],
        expected_prereqs=obj['prereq_pairs'],
    )
    # Count dependencies reused in this plan
    reused_edges = [e for e in graph.edges if e['from'] in step_set and e['to'] in step_set]
    savant_reused = [e for e in reused_edges if e.get('source_mechanism') != 'deterministic_schema']

    return {
        'objective_id': obj['id'],
        'raw_steps': len(steps),
        'valid_tool_steps': len(valid_steps),
        'valid_tool_rate': round(len(valid_steps) / len(steps), 3) if steps else 0.0,
        'overall_status': sim['overall_status'],
        'tool_selection_valid': sim['tool_selection_valid'],
        'required_params_available': sim['required_params_available'],
        'step_feasibility_ok': sim['step_feasibility_ok'],
        'dependency_and_prereq_satisfied': sim['dependency_and_prereq_satisfied'],
        'objective_milestones_met': sim['objective_milestones_met'],
        'milestones_hit': sum(1 for v in milestones_hit.values() if v),
        'milestones_total': len(obj['milestones']),
        'prereq_ordered_hits': prereq_hits,
        'prereq_ordered_total': len(obj['prereq_pairs']),
        'sandbox_pass': sim['pass'],
        'sandbox_executed': sim['steps_executed'],
        'sandbox_total': sim['steps_total'],
        'reused_edges_total': len(reused_edges),
        'reused_savant_edges': len(savant_reused),
        'steps': valid_steps,
    }


COMPILE_PROPS = {
    'edges': compiler.COMPILER_PROPS['edges'],
    'missing_or_uncertain': {'type': 'array', 'items': {'type': 'string'}},
}

PLAN_PROPS = {
    'steps': {
        'type': 'array',
        'items': {
            'type': 'object',
            'additionalProperties': False,
            'required': ['tool_id', 'purpose', 'inputs_from', 'transformation'],
            'properties': {
                'tool_id': {'type': 'string'},
                'purpose': {'type': 'string'},
                'inputs_from': {'type': 'array', 'items': {'type': 'string'}},
                'transformation': {'type': 'string'},
            },
        },
    },
    'dependencies': compiler.COMPILER_PROPS['edges'],
    'missing_or_uncertain': {'type': 'array', 'items': {'type': 'string'}},
    'follow_up_queries': {'type': 'array', 'items': {'type': 'string'}},
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--mode', choices=['atlas_det', 'atlas_global_1m', 'atlas_hybrid_ret', 'direct_full', 'strong_ret', 'reuse_eval', 'compact_reuse'], required=True)
    p.add_argument('--obj-id', help='For direct_full or strong_ret')
    p.add_argument('--graph-file', type=Path, help='For reuse_eval')
    p.add_argument('--run-id', required=True)
    p.add_argument('--live-verified-free', type=Path)
    a = p.parse_args()

    out_dir = ROOT / 'runs'
    out_dir.mkdir(parents=True, exist_ok=True)
    nodes = json.loads((ROOT / 'catalogs' / 'catalog_2376_full.json').read_text(encoding='utf-8'))
    objs = json.loads((ROOT / 'flagship_objectives.json').read_text(encoding='utf-8'))['objectives']
    obj_map = {o['id']: o for o in objs}
    det_graph = compiler.compile_deterministic(nodes)

    if a.mode == 'atlas_det':
        results = []
        for o in objs:
            t0 = time.monotonic()
            pl = planner.plan_workflow(det_graph, o['goal'], known_inputs={'email': 'user@acme.com'}, max_seed_tools=24)
            dt_ms = round((time.monotonic() - t0) * 1000, 2)
            ev = evaluate_plan(o, pl['ordered_steps'], det_graph)
            ev['plan_latency_ms'] = dt_ms
            results.append(ev)
        (out_dir / f'{a.run_id}.score.json').write_text(json.dumps({'mode': 'atlas_det', 'results': results}, indent=2), encoding='utf-8')
        print(json.dumps(results, indent=2))
        return

    if a.mode == 'reuse_eval':
        g = ActionGraph.load(a.graph_file)
        results = []
        for o in objs:
            t0 = time.monotonic()
            pl = planner.plan_workflow(g, o['goal'], known_inputs={'email': 'user@acme.com'}, max_seed_tools=24)
            dt_ms = round((time.monotonic() - t0) * 1000, 2)
            ev = evaluate_plan(o, pl['ordered_steps'], g)
            ev['plan_latency_ms'] = dt_ms
            results.append(ev)
        (out_dir / f'{a.run_id}.score.json').write_text(json.dumps({'mode': 'reuse_eval', 'graph': str(a.graph_file), 'results': results}, indent=2), encoding='utf-8')
        print(json.dumps(results, indent=2))
        return

    if a.mode == 'compact_reuse':
        v1.load_key_and_guard(a.live_verified_free)
        g = ActionGraph.load(a.graph_file)
        obj = obj_map[a.obj_id]
        t0 = time.monotonic()
        seeds, res = planner.resolve_goal_with_savant(g, obj['goal'], out_dir, a.run_id)
        pl = planner.plan_workflow(g, obj['goal'], known_inputs={'email': 'user@acme.com'}, seed_override=seeds)
        dt_s = round(time.monotonic() - t0, 3)
        ev = evaluate_plan(obj, pl['ordered_steps'], g)
        ev.update({
            'mode': 'compact_reuse',
            'usage': res.get('usage'),
            'elapsed_s': dt_s,
            'prerequisites_added_by_graph': len(pl['prerequisites_added']),
            'missing_inputs_count': len(pl['missing_inputs']),
        })
        (out_dir / f'{a.run_id}.score.json').write_text(json.dumps(ev, indent=2), encoding='utf-8')
        print(json.dumps({k: v for k, v in ev.items() if k != 'steps'}, indent=2))
        return

    key = v1.load_key_and_guard(a.live_verified_free)
    transport = compiler._load_transport()
    transport.OUTPUT = out_dir

    if a.mode in ('atlas_global_1m', 'atlas_hybrid_ret'):
        if a.mode == 'atlas_global_1m':
            sel = nodes
            mech = 'savant_global_1m'
        else:
            all_goals = ' '.join(o['goal'] for o in objs[:3])
            sel = service_aware_dep_retrieve(nodes, det_graph, [all_goals], budget_bytes=600000)
            mech = 'savant_hybrid_retrieval_150k'

        det_sample = [{'from': e['from'], 'to': e['to'], 'field': e['field']} for e in det_graph.edges[:40]]
        cat_json = json.dumps(sel, separators=(',', ':'))
        prompt = (
            f"Return JSON only. You are Action Atlas compiling semantic dependencies across {len(sel)} tools.\n"
            "Emit up to 60 high-confidence semantic edges in 'edges' covering: cross-platform identity resolution, "
            "bare-ID REST mappings (e.g. Stripe charge/refund/customer, PagerDuty service/oncall/user/incident, "
            "Slack lookupByEmail/conversations.list/join/chat.postMessage/history, Jira list_projects/create_issue/get_transitions/transition_issue, "
            "Twilio incomingPhoneNumber/createMessage/fetchMessage, GitHub PRs/commits/workflow_runs), "
            "conditional/permission prerequisites, verification, and compensation edges.\n"
            "Mark org-specific assumptions in 'missing_or_uncertain' and certainty='uncertain'. Use ONLY exact CATALOG IDs.\n\n"
            f"DETERMINISTIC_EDGES_ALREADY_BUILT ({len(det_graph.edges)} total, sample):\n{json.dumps(det_sample)}\n\n"
            f"CATALOG ({len(sel)} tools, {len(cat_json.encode('utf-8'))} bytes):\n{cat_json}"
        )
        res = transport.invoke(a.run_id, prompt, COMPILE_PROPS, key, 30000, 660)
        sav_edges = []
        if res.get('status') == 'completed' and res.get('output'):
            for e in json.loads(res['output']).get('edges', []):
                e['source_mechanism'] = mech
                sav_edges.append(e)
        merged = ActionGraph(nodes, det_graph.edges + sav_edges, metadata={
            'compiler': a.mode, 'run_id': a.run_id, 'tools_in_context': len(sel),
            'usage': res.get('usage'), 'elapsed_s': res.get('elapsed_s'), 'status': res.get('status'),
        })
        merged.metadata['coverage_ledger'] = merged.coverage_ledger(inspected_ids={n['id'] for n in sel})
        graph_path = out_dir / f'{a.run_id}.graph.json'
        merged.save(graph_path)
        audit = semantic_audit.audit_graph(ActionGraph(nodes, sav_edges))

        # Now run production planner + sandbox across ALL 4 objectives at 0 extra API calls!
        evals = []
        for o in objs:
            t0 = time.monotonic()
            pl = planner.plan_workflow(merged, o['goal'], known_inputs={'email': 'user@acme.com'}, max_seed_tools=24)
            dt_ms = round((time.monotonic() - t0) * 1000, 2)
            ev = evaluate_plan(o, pl['ordered_steps'], merged)
            ev['plan_latency_ms'] = dt_ms
            ev['prerequisites_added_by_graph'] = len(pl['prerequisites_added'])
            evals.append(ev)
        summary = {
            'mode': a.mode, 'run_id': a.run_id, 'status': res.get('status'),
            'usage': res.get('usage'), 'compile_elapsed_s': res.get('elapsed_s'),
            'savant_edges_added': len(sav_edges), 'doc_grounded_rate': audit['doc_grounded_rate'],
            'coverage_ledger': merged.metadata['coverage_ledger'], 'objectives': evals,
        }
        (out_dir / f'{a.run_id}.score.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        print(json.dumps({k: v for k, v in summary.items() if k != 'objectives'}, indent=2))
        for ev in evals:
            print('  OBJ:', ev['objective_id'], 'milestones=', f"{ev['milestones_hit']}/{ev['milestones_total']}", 'prereqs=', f"{ev['prereq_ordered_hits']}/{ev['prereq_ordered_total']}", 'sandbox=', ev['sandbox_pass'], 'reused_savant=', ev['reused_savant_edges'])
        return

    obj = obj_map[a.obj_id]
    if a.mode == 'direct_full':
        cat_json = json.dumps(nodes, separators=(',', ':'))
        prompt = (
            f"Return JSON only. You are a multi-service workflow planner seeing {len(nodes)} tools.\n"
            "Produce an executable dependency-ordered plan in 'steps' and semantic 'dependencies' for the OBJECTIVE.\n"
            "Use ONLY exact CATALOG tool IDs. Flag org-dependent assumptions in 'missing_or_uncertain'.\n\n"
            f"OBJECTIVE:\n{obj['goal']}\n\nCATALOG:\n{cat_json}"
        )
        res = transport.invoke(a.run_id, prompt, PLAN_PROPS, key, 30000, 660)
        if res.get('status') == 'completed' and res.get('output'):
            ans = json.loads(res['output'])
            steps = [s['tool_id'] for s in ans.get('steps', [])]
            ev = evaluate_plan(obj, steps, ActionGraph(nodes, ans.get('dependencies', [])))
            ev.update({'usage': res.get('usage'), 'elapsed_s': res.get('elapsed_s'), 'status': 'completed'})
        else:
            ev = {'objective_id': obj['id'], 'status': res.get('status'), 'error': res.get('error'), 'elapsed_s': res.get('elapsed_s')}
        (out_dir / f'{a.run_id}.score.json').write_text(json.dumps(ev, indent=2), encoding='utf-8')
        print(json.dumps({k: v for k, v in ev.items() if k != 'steps'}, indent=2))
        return

    if a.mode == 'strong_ret':
        # 2-round Adaptive + Service-Aware + Dependency-Expanded High-Budget (~150K-220K tokens) Retrieval
        sel1 = service_aware_dep_retrieve(nodes, det_graph, [obj['goal']], budget_bytes=450000)
        prompt1 = (
            f"Return JSON only. You are a multi-service workflow planner seeing {len(sel1)} retrieved tools.\n"
            "Produce an executable plan in 'steps' and 'dependencies'. If any required tools for the OBJECTIVE "
            "are missing from this excerpt, list specific search queries in 'follow_up_queries'.\n\n"
            f"OBJECTIVE:\n{obj['goal']}\n\nCATALOG:\n{json.dumps(sel1, separators=(',', ':'))}"
        )
        res1 = transport.invoke(f'{a.run_id}_p1', prompt1, PLAN_PROPS, key, 30000, 660)
        q2 = []
        if res1.get('status') == 'completed' and res1.get('output'):
            q2 = json.loads(res1['output']).get('follow_up_queries', [])[:6]
        sel2 = service_aware_dep_retrieve(nodes, det_graph, [obj['goal'], *q2], budget_bytes=750000, existing_ids={n['id'] for n in sel1})
        prompt2 = (
            f"Return JSON only. Revised pass with {len(sel2)} retrieved tools (accumulated across rounds).\n"
            "Produce the complete executable plan in 'steps' and 'dependencies' for the OBJECTIVE.\n\n"
            f"OBJECTIVE:\n{obj['goal']}\n\nCATALOG:\n{json.dumps(sel2, separators=(',', ':'))}"
        )
        res2 = transport.invoke(f'{a.run_id}_p2', prompt2, PLAN_PROPS, key, 30000, 660)
        final_res = res2 if res2.get('status') == 'completed' else res1
        u1, u2 = res1.get('usage') or {}, res2.get('usage') or {}
        tot_usage = {
            'input_tokens': u1.get('input_tokens', 0) + u2.get('input_tokens', 0),
            'p2_input_tokens': u2.get('input_tokens', 0),
            'output_tokens': u1.get('output_tokens', 0) + u2.get('output_tokens', 0),
            'reasoning_tokens': (u1.get('output_tokens_details') or {}).get('reasoning_tokens', 0) + (u2.get('output_tokens_details') or {}).get('reasoning_tokens', 0),
        }
        if final_res.get('status') == 'completed' and final_res.get('output'):
            ans = json.loads(final_res['output'])
            steps = [s['tool_id'] for s in ans.get('steps', [])]
            ev = evaluate_plan(obj, steps, ActionGraph(nodes, ans.get('dependencies', [])))
            ev.update({'usage': tot_usage, 'elapsed_s': round(res1.get('elapsed_s', 0) + res2.get('elapsed_s', 0), 3), 'tools_p1': len(sel1), 'tools_p2': len(sel2), 'status': 'completed'})
        else:
            ev = {'objective_id': obj['id'], 'status': final_res.get('status'), 'usage': tot_usage}
        (out_dir / f'{a.run_id}.score.json').write_text(json.dumps(ev, indent=2), encoding='utf-8')
        print(json.dumps({k: v for k, v in ev.items() if k != 'steps'}, indent=2))


if __name__ == '__main__':
    main()
