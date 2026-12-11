"""Generic stateful read-only/sandbox workflow executor with 6-part status separation."""
from __future__ import annotations
from typing import Any

from graph import ActionGraph


def simulate_plan(
    graph: ActionGraph,
    ordered_steps: list[str],
    initial_context: dict[str, Any] | None = None,
    expected_milestones: dict[str, list[str]] | None = None,
    expected_prereqs: list[list[list[str]]] | None = None,
) -> dict:
    """Simulate executing ordered_steps and separate tool validity, params, step feasibility, prereqs, milestones, and overall status."""
    available_fields: set[str] = set((initial_context or {}).keys())
    executed: set[str] = set()
    trace: list[dict] = []
    invalid_tools: list[str] = []
    blocked_steps: list[dict] = []
    missing_required_params: list[dict] = []

    for idx, tool_id in enumerate(ordered_steps):
        node = graph.nodes_by_id.get(tool_id)
        if not node:
            invalid_tools.append(tool_id)
            trace.append({'step': idx + 1, 'tool_id': tool_id, 'status': 'INVALID_TOOL', 'reason': 'Unknown tool ID'})
            continue

        req_inputs = set(((node.get('input_schema') or {}).get('required') or []))
        unmet_prereqs = []
        for e in graph.prerequisites_for(tool_id):
            if e['certainty'] == 'uncertain':
                continue
            field = e.get('field', '').split('->')[-1]
            if e['type'] in {'conditional_prerequisite', 'permission_state_prerequisite'}:
                if e['from'] not in executed and (not field or field not in available_fields):
                    unmet_prereqs.append(f"requires {e['from']} ({e['type']}: {e['field']})")
            elif e['type'] in {'data_dependency', 'semantic_id_mapping'}:
                if e['from'] not in executed and field and field in req_inputs and field not in available_fields:
                    unmet_prereqs.append(f"requires {e['from']} ({e['type']}: {e['field']})")

        missing_req = sorted(r for r in req_inputs if r not in available_fields)
        for r in missing_req:
            missing_required_params.append({'step': idx + 1, 'tool_id': tool_id, 'parameter': r})

        if unmet_prereqs:
            item = {
                'step': idx + 1,
                'tool_id': tool_id,
                'toolkit': node.get('toolkit'),
                'status': 'BLOCKED',
                'reason': '; '.join(unmet_prereqs),
            }
            blocked_steps.append(item)
            trace.append(item)
        else:
            executed.add(tool_id)
            out_props = set(((node.get('output_schema') or {}).get('properties') or {}).keys())
            available_fields |= out_props
            for e in graph.edges:
                if e['from'] == tool_id and e['field']:
                    available_fields.add(e['field'].split('->')[-1])
            trace.append({
                'step': idx + 1,
                'tool_id': tool_id,
                'toolkit': node.get('toolkit'),
                'status': 'OK_SANDBOX',
                'produced_fields': sorted(list(out_props))[:8],
            })

    tool_selection_valid = (len(invalid_tools) == 0) and (len(ordered_steps) > 0)
    step_feasibility_ok = (len(blocked_steps) == 0) and tool_selection_valid

    # Objective milestones & alternative prerequisite path validation
    milestones_ok = True
    milestones_hit = None
    milestones_total = None
    if expected_milestones is not None:
        milestones_total = len(expected_milestones)
        milestones_hit = sum(1 for alts in expected_milestones.values() if executed & set(alts))
        milestones_ok = (milestones_hit == milestones_total)

    prereqs_ok = True
    prereqs_hit = None
    prereqs_total = None
    if expected_prereqs is not None:
        pos = {tid: i for i, tid in enumerate(ordered_steps) if tid in executed}
        prereqs_total = len(expected_prereqs)
        prereqs_hit = sum(
            1 for srcs, dsts in expected_prereqs
            if any(s in pos and d in pos and pos[s] < pos[d] for s in srcs for d in dsts)
        )
        prereqs_ok = (prereqs_hit == prereqs_total)

    if invalid_tools:
        overall_status = 'INVALID_TOOLS'
    elif blocked_steps:
        overall_status = 'BLOCKED_PLAN'
    elif not ordered_steps or not (milestones_ok and prereqs_ok):
        overall_status = 'INCOMPLETE_PLAN'
    else:
        overall_status = 'COMPLETED_OBJECTIVE'

    complete_success = (overall_status == 'COMPLETED_OBJECTIVE')
    return {
        'overall_status': overall_status,
        'pass': complete_success,
        'tool_selection_valid': tool_selection_valid,
        'required_params_available': len(missing_required_params) == 0,
        'missing_required_params_count': len(missing_required_params),
        'step_feasibility_ok': step_feasibility_ok,
        'dependency_and_prereq_satisfied': (len(blocked_steps) == 0) and prereqs_ok,
        'objective_milestones_met': milestones_ok,
        'milestones_hit': milestones_hit,
        'milestones_total': milestones_total,
        'prereqs_hit': prereqs_hit,
        'prereqs_total': prereqs_total,
        'steps_executed': len(executed),
        'steps_total': len(ordered_steps),
        'trace': trace,
    }
