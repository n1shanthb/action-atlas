"""Flagship 1M+ Token Multi-Service Agent Workflow Experiment (2,376 Tools, 6 Services).

Compares Full-Context Savant over the authentic uncompressed 2,376-tool catalog (~4.87 MB / 1M+ tokens)
against Strong Adaptive Retrieval with identical deterministic foundations and sandbox validation.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ATLAS_DIR = ROOT.parent.parent / 'action_atlas'
sys.path.insert(0, str(ATLAS_DIR))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / 'action_atlas'))

import compiler
import sandbox
from graph import ActionGraph
import run_v2
import run_action_atlas as v1
import semantic_audit

UNSEEN_OBJECTIVE = (
    "A customer reports a failed Stripe charge on a subscription invoice. "
    "1) Look up the failed Stripe charge and customer email; "
    "2) Find the PagerDuty billing service and current on-call engineer's user details; "
    "3) Look up the engineer in Slack by email, list/join the #billing-incidents Slack channel, and post an incident alert; "
    "4) Create a PagerDuty incident on the billing service; "
    "5) List Jira projects and create a tracking Jira issue; "
    "6) Look up an active Twilio incoming phone number, send an SMS escalation to the on-call engineer, and verify message delivery; "
    "7) Issue a Stripe refund for the failed charge and verify the updated charge/refund status."
)

# Independently annotated expected milestone capabilities & prerequisite pairs for the unseen 6-service objective
EXPECTED_MILESTONES = {
    'stripe_charge_lookup': {'STRIPE_GETCHARGES', 'STRIPE_GETCHARGESCHARGE', 'STRIPE_GETPAYMENTINTENTS', 'STRIPE_GETCUSTOMERS', 'STRIPE_GETCUSTOMERSCUSTOMER'},
    'stripe_refund': {'STRIPE_POSTREFUNDS'},
    'stripe_verify': {'STRIPE_GETCHARGESCHARGE', 'STRIPE_GETREFUNDSREFUND', 'STRIPE_GETREFUNDS'},
    'pagerduty_service_oncall': {'PAGERDUTY_LISTSERVICES', 'PAGERDUTY_LISTONCALLS', 'PAGERDUTY_GETUSER', 'PAGERDUTY_LISTUSERS'},
    'pagerduty_incident': {'PAGERDUTY_CREATEINCIDENT'},
    'slack_user_join_post': {'SLACK_USERS_LOOKUPBYEMAIL', 'SLACK_CONVERSATIONS_LIST', 'SLACK_CONVERSATIONS_JOIN', 'SLACK_CHAT_POSTMESSAGE'},
    'jira_project_issue': {'JIRA_LIST_PROJECTS', 'JIRA_CREATE_ISSUE'},
    'twilio_number_sms_verify': {'TWILIO_LISTINCOMINGPHONENUMBER', 'TWILIO_CREATEMESSAGE', 'TWILIO_FETCHMESSAGE'},
}

EXPECTED_PREREQ_EDGES = [
    ('STRIPE_GETCHARGES', 'STRIPE_POSTREFUNDS'),
    ('STRIPE_POSTREFUNDS', 'STRIPE_GETCHARGESCHARGE'),
    ('PAGERDUTY_LISTSERVICES', 'PAGERDUTY_CREATEINCIDENT'),
    ('PAGERDUTY_LISTONCALLS', 'PAGERDUTY_GETUSER'),
    ('SLACK_CONVERSATIONS_LIST', 'SLACK_CONVERSATIONS_JOIN'),
    ('SLACK_CONVERSATIONS_JOIN', 'SLACK_CHAT_POSTMESSAGE'),
    ('JIRA_LIST_PROJECTS', 'JIRA_CREATE_ISSUE'),
    ('TWILIO_LISTINCOMINGPHONENUMBER', 'TWILIO_CREATEMESSAGE'),
    ('TWILIO_CREATEMESSAGE', 'TWILIO_FETCHMESSAGE'),
]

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
}


def score_flagship(ans: dict, nodes: list[dict], det_graph: ActionGraph) -> dict:
    node_ids = {n['id'] for n in nodes}
    steps = [s['tool_id'] for s in ans.get('steps', []) if s.get('tool_id') in node_ids]
    step_set = set(steps)

    # Milestone coverage across all 6 services
    milestones_hit = {k: bool(step_set & v) for k, v in EXPECTED_MILESTONES.items()}

    # Ordering & prerequisite verification
    pos = {tid: i for i, tid in enumerate(steps)}
    prereq_ordered = []
    for src, dst in EXPECTED_PREREQ_EDGES:
        # Allow equivalent Stripe verify
        if src == 'STRIPE_POSTREFUNDS' and dst == 'STRIPE_GETCHARGESCHARGE':
            ok = src in pos and any(v in pos and pos[src] < pos[v] for v in ('STRIPE_GETCHARGESCHARGE', 'STRIPE_GETREFUNDSREFUND', 'STRIPE_GETREFUNDS'))
        elif src == 'PAGERDUTY_LISTONCALLS' and dst == 'PAGERDUTY_GETUSER':
            ok = ('PAGERDUTY_GETUSER' in pos and ('PAGERDUTY_LISTONCALLS' in pos and pos['PAGERDUTY_LISTONCALLS'] < pos['PAGERDUTY_GETUSER'])) or ('PAGERDUTY_LISTUSERS' in pos)
        else:
            ok = src in pos and dst in pos and pos[src] < pos[dst]
        prereq_ordered.append({'from': src, 'to': dst, 'ordered_ok': ok})

    # Combine deterministic + Savant edges and run stateful sandbox
    sav_edges = [{**e, 'source_mechanism': 'savant_flagship'} for e in ans.get('dependencies', [])]
    combined_graph = ActionGraph(nodes, det_graph.edges + sav_edges)
    sim = sandbox.simulate_plan(combined_graph, steps, initial_context={'email': 'user@acme.com', 'Text': 'alert'})
    audit = semantic_audit.audit_graph(ActionGraph(nodes, sav_edges))

    return {
        'step_count': len(steps),
        'valid_tool_steps': len(steps),
        'raw_step_count': len(ans.get('steps', [])),
        'milestones_hit': sum(1 for v in milestones_hit.values() if v),
        'milestones_total': len(EXPECTED_MILESTONES),
        'milestone_details': milestones_hit,
        'prereq_ordered_hits': sum(1 for p in prereq_ordered if p['ordered_ok']),
        'prereq_ordered_total': len(prereq_ordered),
        'prereq_details': prereq_ordered,
        'sandbox_pass': sim['pass'],
        'sandbox_executed': sim['steps_executed'],
        'sandbox_total': sim['steps_total'],
        'sandbox_blocked': [t for t in sim['trace'] if t['status'] != 'OK_SANDBOX'],
        'savant_edge_count': len(sav_edges),
        'doc_grounded_rate': audit['doc_grounded_rate'],
        'structural_validity_rate': audit['structural_validity_rate'],
        'missing_or_uncertain': ans.get('missing_or_uncertain', []),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--arm', choices=['full', 'retrieval'], required=True)
    p.add_argument('--run-id', required=True)
    p.add_argument('--live-verified-free', type=Path, required=True)
    a = p.parse_args()

    key = v1.load_key_and_guard(a.live_verified_free)
    out_dir = ROOT / 'runs'
    out_dir.mkdir(parents=True, exist_ok=True)

    nodes = json.loads((ROOT / 'catalogs' / 'catalog_2376_full.json').read_text(encoding='utf-8'))
    det_graph = compiler.compile_deterministic(nodes)
    det_summary = [{'from': e['from'], 'to': e['to'], 'field': e['field']} for e in det_graph.edges[:40]]

    if a.arm == 'full':
        sel = nodes
    else:
        # Strong adaptive retrieval: Pass 1 BM25 over objective + 6 service keywords (~150KB), then Pass 2 expansion (~200KB)
        queries = [
            UNSEEN_OBJECTIVE,
            'stripe charge customer refund payment_intent',
            'pagerduty service oncall user incident',
            'slack lookupByEmail conversations list join chat postMessage',
            'jira list projects create issue',
            'twilio incoming phone number create message fetch message',
        ]
        sel = run_v2.retrieve_nodes(nodes, queries, budget_bytes=180000)

    transport = compiler._load_transport()
    transport.OUTPUT = out_dir

    # Use raw uncompressed schemas for full (targeting 1M+ tokens)
    catalog_json = json.dumps(sel, separators=(',', ':'))
    prompt = (
        f"Return JSON only. You are Action Atlas, a dependency-aware multi-service workflow planner seeing "
        f"{len(sel)} tools across services.\n"
        "Produce a concise, executable, dependency-ordered execution plan in 'steps' for the OBJECTIVE below, "
        "and list the critical semantic 'dependencies' (producer->consumer, cross-platform identity, permission/state "
        "prerequisites, and verification edges) with grounded schema/doc 'evidence'.\n"
        "Rules: Use ONLY exact tool IDs from CATALOG. Mark any org-dependent or undocumented assumptions in "
        "'missing_or_uncertain' and certainty='uncertain'.\n\n"
        f"OBJECTIVE:\n{UNSEEN_OBJECTIVE}\n\n"
        f"DETERMINISTIC_SCHEMA_SAMPLE ({len(det_graph.edges)} total deterministic edges, sample):\n{json.dumps(det_summary)}\n\n"
        f"CATALOG ({len(sel)} tools, {len(catalog_json.encode('utf-8'))} bytes):\n{catalog_json}"
    )

    res = transport.invoke(a.run_id, prompt, PLAN_PROPS, key, 30000, 660)
    if res.get('status') == 'completed' and res.get('output'):
        ans = json.loads(res['output'])
        sc = score_flagship(ans, nodes, det_graph)
        sc['usage'] = res.get('usage')
        sc['elapsed_s'] = res.get('elapsed_s')
        sc['prompt_bytes'] = len(prompt.encode('utf-8'))
        sc['tools_in_context'] = len(sel)
        (out_dir / f'{a.run_id}.score.json').write_text(json.dumps(sc, indent=2), encoding='utf-8')
        print(json.dumps({k: v for k, v in sc.items() if k not in ('milestone_details', 'prereq_details', 'sandbox_blocked')}, indent=2))
    else:
        (out_dir / f'{a.run_id}.score.json').write_text(json.dumps({'status': res.get('status'), 'error': res.get('error'), 'provider_code': res.get('provider_code'), 'usage': res.get('usage'), 'elapsed_s': res.get('elapsed_s')}, indent=2), encoding='utf-8')
        print('FAILED:', res.get('status'), res.get('error'), res.get('provider_code'))


if __name__ == '__main__':
    main()
