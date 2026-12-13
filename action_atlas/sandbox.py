"""Generic stateful read-only/contractual sandbox workflow simulator with explicit status & binding provenance."""
from __future__ import annotations
from typing import Any

from graph import ActionGraph
import planner

EQUIVALENCE_REGISTRY_V1: dict[str, dict] = {
    'STRIPE_POSTREFUNDS': {
        'equivalent_tools': ['STRIPE_POSTCHARGESCHARGEREFUNDS'],
        'reason': 'Both POST /v1/refunds and POST /v1/charges/{charge}/refunds create a Refund object for a charge under refund_approval.',
        'non_equivalent_excluded': {'STRIPE_POSTCHARGESCHARGEREFUND': 'Returns Charge object instead of Refund object'},
    },
    'STRIPE_GETREFUNDSREFUND': {
        'equivalent_tools': ['STRIPE_GETCHARGESCHARGEREFUNDSREFUND'],
        'reason': 'Both GET /v1/refunds/{refund} and GET /v1/charges/{charge}/refunds/{refund} retrieve an existing Refund object.',
    },
}


def simulate_plan(
    graph: ActionGraph,
    ordered_steps: list[str],
    initial_context: dict[str, Any] | None = None,
    expected_milestones: dict[str, list[str]] | None = None,
    expected_prereqs: list[list[list[str]]] | None = None,
    org_config: dict[str, Any] | None = None,
    authorizations: dict[str, bool] | None = None,
    contract: dict | None = None,
    cycle_detected: list[str] | None = None,
    selection_rules: dict[str, str] | None = None,
    equivalence_rules: dict[str, dict] | None = None,
) -> dict:
    """Simulate executing ordered_steps and separate tool validity, bindings, prereqs, cycles, milestones, and objective assessment."""
    known = dict(initial_context or {})
    org_cfg = dict(org_config or {})
    auths = dict(authorizations or {})
    missing_services = list((contract or {}).get('missing_services') or [])

    if missing_services:
        return {
            'simulation_notice': 'SIMULATED_CONTRACT_EXECUTION_ONLY — No live third-party API calls executed.',
            'overall_status': 'UNAVAILABLE_SERVICES',
            'pass': False,
            'objective_completion_assessment': f"Blocked: requested services unavailable in active graph: {', '.join(missing_services)}",
            'tool_selection_valid': False,
            'required_params_available': False,
            'missing_required_params_count': 0,
            'missing_bindings': [],
            'unsupported_bindings': [],
            'step_feasibility_ok': False,
            'dependency_and_prereq_satisfied': False,
            'objective_milestones_met': False,
            'planned_milestones': 0,
            'simulated_completed_milestones': 0,
            'milestones_hit': 0,
            'milestones_total': len(expected_milestones) if expected_milestones else None,
            'prereqs_hit': 0,
            'prereqs_total': len(expected_prereqs) if expected_prereqs else None,
            'unsatisfied_prerequisites': [],
            'invalid_tool_references': [],
            'blocked_steps': [],
            'missing_authorizations': [],
            'cycle_detected': [],
            'steps_visited': 0,
            'steps_attempted': 0,
            'steps_blocked': 0,
            'steps_successfully_simulated': 0,
            'steps_executed': 0,
            'steps_total': 0,
            'trace': [],
        }

    if cycle_detected:
        return {
            'simulation_notice': 'SIMULATED_CONTRACT_EXECUTION_ONLY — No live third-party API calls executed.',
            'overall_status': 'CYCLE_DETECTED',
            'pass': False,
            'objective_completion_assessment': f"Blocked: dependency cycle detected: {' -> '.join(cycle_detected)}",
            'tool_selection_valid': False,
            'required_params_available': False,
            'missing_required_params_count': 0,
            'missing_bindings': [],
            'unsupported_bindings': [],
            'step_feasibility_ok': False,
            'dependency_and_prereq_satisfied': False,
            'objective_milestones_met': False,
            'planned_milestones': 0,
            'simulated_completed_milestones': 0,
            'milestones_hit': 0,
            'milestones_total': len(expected_milestones) if expected_milestones else None,
            'prereqs_hit': 0,
            'prereqs_total': len(expected_prereqs) if expected_prereqs else None,
            'unsatisfied_prerequisites': [],
            'invalid_tool_references': [],
            'blocked_steps': [],
            'missing_authorizations': [],
            'cycle_detected': cycle_detected,
            'steps_visited': 0,
            'steps_attempted': 0,
            'steps_blocked': 0,
            'steps_successfully_simulated': 0,
            'steps_executed': 0,
            'steps_total': len(ordered_steps),
            'trace': [],
        }

    executed_list: list[str] = []
    executed: set[str] = set()
    visited_steps = 0
    attempted_steps = 0
    trace: list[dict] = []
    invalid_tools: list[str] = []
    blocked_steps: list[dict] = []
    missing_bindings: list[dict] = []
    unsupported_bindings: list[dict] = []
    unsatisfied_prerequisites: list[dict] = []
    missing_authorizations: list[dict] = []

    for idx, tool_id in enumerate(ordered_steps):
        visited_steps += 1
        node = graph.nodes_by_id.get(tool_id)
        if not node:
            invalid_tools.append(tool_id)
            trace.append({'step': idx + 1, 'tool_id': tool_id, 'status': 'INVALID_TOOL', 'reason': 'Unknown tool ID'})
            continue
        attempted_steps += 1

        bindings = planner._resolve_step_bindings(graph, tool_id, executed_list, known, org_cfg, auths, selection_rules=selection_rules)
        step_missing = [b for b in bindings if not b['resolved'] and b['classification'] == 'missing_input']
        step_unsupported = [b for b in bindings if not b['resolved'] and b['classification'] == 'unsupported_binding']
        step_unauth = [b for b in bindings if not b['resolved'] and b['classification'] == 'explicit_authorization']

        for b in step_missing:
            missing_bindings.append({'step': idx + 1, 'tool_id': tool_id, 'parameter': b['parameter'], 'classification': b['classification']})
        for b in step_unsupported:
            unsupported_bindings.append({'step': idx + 1, 'tool_id': tool_id, 'parameter': b['parameter'], 'reason': b['source']})
        for b in step_unauth:
            missing_authorizations.append({'step': idx + 1, 'tool_id': tool_id, 'authorization': b['parameter']})

        resolved_params = {b['parameter'] for b in bindings if b['resolved']}
        unmet_prereqs = []
        for e in graph.prerequisites_for(tool_id):
            if not graph.is_executable_edge(e):
                continue
            field = (e.get('field') or '').split('->')[-1]
            req_inputs = set(((node.get('input_schema') or {}).get('required') or []))
            if e['type'] in {'conditional_prerequisite', 'permission_state_prerequisite'}:
                if e['from'] not in executed and field not in known and field not in org_cfg:
                    msg = f"requires {e['from']} ({e['type']}: {e['field']})"
                    unmet_prereqs.append(msg)
                    unsatisfied_prerequisites.append({'step': idx + 1, 'tool_id': tool_id, 'requires': e['from'], 'type': e['type'], 'field': e['field']})
            elif e['type'] in {'data_dependency', 'semantic_id_mapping', 'cross_platform_identity', 'cross_platform_semantic'}:
                if e['from'] not in executed and field and field in req_inputs and field not in resolved_params:
                    msg = f"requires {e['from']} ({e['type']}: {e['field']})"
                    unmet_prereqs.append(msg)
                    unsatisfied_prerequisites.append({'step': idx + 1, 'tool_id': tool_id, 'requires': e['from'], 'type': e['type'], 'field': e['field']})

        if unmet_prereqs or step_unauth or step_missing or step_unsupported:
            reasons = (
                list(unmet_prereqs)
                + [f"missing authorization: {a['parameter']}" for a in step_unauth]
                + [f"missing required input: {m['parameter']}" for m in step_missing]
                + [f"unsupported binding: {u['parameter']} ({u['source']})" for u in step_unsupported]
            )
            item = {
                'step': idx + 1,
                'tool_id': tool_id,
                'toolkit': node.get('toolkit'),
                'status': 'BLOCKED',
                'reason': '; '.join(reasons),
                'bindings': bindings,
            }
            blocked_steps.append(item)
            trace.append(item)
        else:
            executed.add(tool_id)
            executed_list.append(tool_id)
            out_props = set(((node.get('output_schema') or {}).get('properties') or {}).keys())
            trace.append({
                'step': idx + 1,
                'tool_id': tool_id,
                'toolkit': node.get('toolkit'),
                'status': 'OK_SANDBOX',
                'produced_fields': sorted(list(out_props))[:8],
                'bindings': bindings,
            })

    tool_selection_valid = (len(invalid_tools) == 0) and (len(ordered_steps) > 0)
    step_feasibility_ok = (len(blocked_steps) == 0) and tool_selection_valid

    planned_set = set(ordered_steps)
    if expected_milestones is not None and len(expected_milestones) > 0:
        milestones_total = len(expected_milestones)
        planned_milestones = sum(1 for alts in expected_milestones.values() if planned_set & set(alts))
        simulated_completed_milestones = sum(1 for alts in expected_milestones.values() if executed & set(alts))
        milestones_ok = (simulated_completed_milestones == milestones_total)
        milestones_known = True
    else:
        milestones_total = None
        planned_milestones = None
        simulated_completed_milestones = None
        milestones_ok = False
        milestones_known = False

    if expected_prereqs is not None:
        pos = {tid: i for i, tid in enumerate(ordered_steps) if tid in executed}
        prereqs_total = len(expected_prereqs)
        prereqs_hit = sum(
            1 for srcs, dsts in expected_prereqs
            if any(s in pos and d in pos and pos[s] < pos[d] for s in srcs for d in dsts)
        )
        prereqs_ok = (prereqs_hit == prereqs_total)
        equiv_prereqs_hit = prereqs_hit
        if equivalence_rules:
            def _expand(tids: list[str]) -> set[str]:
                out = set(tids)
                for tid in tids:
                    out.update((equivalence_rules.get(tid) or {}).get('equivalent_tools', []))
                return out
            equiv_prereqs_hit = sum(
                1 for srcs, dsts in expected_prereqs
                if any(s in pos and d in pos and pos[s] < pos[d] for s in _expand(srcs) for d in _expand(dsts))
            )
    else:
        prereqs_total = None
        prereqs_hit = None
        equiv_prereqs_hit = None
        prereqs_ok = True

    params_ok = (len(missing_bindings) == 0) and (len(unsupported_bindings) == 0) and (len(missing_authorizations) == 0)

    if invalid_tools:
        overall_status = 'INVALID_TOOLS'
        assessment = f"Invalid tool references: {', '.join(invalid_tools)}"
    elif blocked_steps or missing_authorizations:
        overall_status = 'BLOCKED_PLAN'
        assessment = f"{len(blocked_steps)} blocked step(s); {len(missing_authorizations)} missing authorization(s)"
    elif not ordered_steps:
        overall_status = 'INCOMPLETE_PLAN'
        assessment = 'No executable steps planned'
    elif not milestones_known:
        overall_status = 'UNVERIFIED_OBJECTIVE'
        assessment = 'Steps simulated, but objective milestones are not verified against an explicit contract'
    elif not (milestones_ok and prereqs_ok):
        overall_status = 'INCOMPLETE_PLAN'
        assessment = f"Milestones {simulated_completed_milestones}/{milestones_total}, prereqs {prereqs_hit}/{prereqs_total}"
    elif not params_ok:
        overall_status = 'BLOCKED_PLAN'
        assessment = f"{len(missing_bindings)} missing parameter binding(s), {len(unsupported_bindings)} unsupported binding(s)"
    else:
        overall_status = 'COMPLETED_OBJECTIVE'
        assessment = f"Simulated objective completed: {simulated_completed_milestones}/{milestones_total} milestones, {prereqs_hit}/{prereqs_total} prereqs, all required bindings resolved"

    complete_success = (overall_status == 'COMPLETED_OBJECTIVE')
    return {
        'simulation_notice': 'SIMULATED_CONTRACT_EXECUTION_ONLY — No live third-party API calls executed.',
        'overall_status': overall_status,
        'pass': complete_success,
        'objective_completion_assessment': assessment,
        'tool_selection_valid': tool_selection_valid,
        'required_params_available': params_ok,
        'missing_required_params_count': len(missing_bindings) + len(unsupported_bindings),
        'missing_bindings': missing_bindings,
        'unsupported_bindings': unsupported_bindings,
        'step_feasibility_ok': step_feasibility_ok,
        'dependency_and_prereq_satisfied': (len(blocked_steps) == 0) and prereqs_ok,
        'objective_milestones_met': milestones_ok,
        'planned_milestones': planned_milestones,
        'simulated_completed_milestones': simulated_completed_milestones,
        'milestones_hit': simulated_completed_milestones,
        'milestones_total': milestones_total,
        'prereqs_hit': prereqs_hit,
        'equiv_prereqs_hit': equiv_prereqs_hit,
        'prereqs_total': prereqs_total,
        'equiv_overall_status': 'COMPLETED_OBJECTIVE' if (milestones_known and milestones_ok and params_ok and not blocked_steps and not invalid_tools and (equiv_prereqs_hit == prereqs_total)) else overall_status,
        'unsatisfied_prerequisites': unsatisfied_prerequisites,
        'invalid_tool_references': invalid_tools,
        'blocked_steps': blocked_steps,
        'missing_authorizations': missing_authorizations,
        'cycle_detected': [],
        'steps_visited': visited_steps,
        'steps_attempted': attempted_steps,
        'steps_blocked': len(blocked_steps),
        'steps_successfully_simulated': len(executed),
        'steps_executed': len(executed),
        'steps_total': len(ordered_steps),
        'trace': trace,
    }
