"""Expanded unit and integration tests for Action Atlas (10 tests)."""
import json
import subprocess
import sys
import time
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ingest
import compiler
import planner
import sandbox
from graph import ActionGraph


class ActionAtlasCoreTests(unittest.TestCase):
    def test_01_mcp_ingestion_and_uncertainty(self):
        mcp = {
            'tools': [
                {'name': 'list_orders', 'description': 'List orders', 'inputSchema': {'type': 'object', 'properties': {}}, 'outputSchema': {'type': 'object', 'properties': {'order_id': {'type': 'string'}}}},
                {'name': 'cancel_order', 'description': 'Cancel order', 'inputSchema': {'type': 'object', 'properties': {'order_id': {'type': 'string'}}, 'required': ['order_id']}},
            ]
        }
        nodes = ingest.ingest_payload(mcp, toolkit_name='shop')
        self.assertEqual(len(nodes), 2)
        g = ActionGraph(nodes, [
            {'from': 'SHOP_LIST_ORDERS', 'to': 'SHOP_CANCEL_ORDER', 'type': 'data_dependency', 'field': 'order_id', 'evidence': ''},
        ])
        self.assertEqual(g.edges[0]['certainty'], 'uncertain')

    def test_02_openapi_v3_ingestion_and_ref_resolution(self):
        spec = {
            'openapi': '3.0.0',
            'info': {'title': 'Demo'},
            'components': {'schemas': {'Item': {'type': 'object', 'properties': {'item_id': {'type': 'string'}}}}},
            'paths': {
                '/items': {
                    'get': {
                        'operationId': 'listItems',
                        'responses': {'200': {'description': 'ok', 'content': {'application/json': {'schema': {'$ref': '#/components/schemas/Item'}}}}},
                    }
                }
            },
        }
        nodes = ingest.ingest_payload(spec, toolkit_name='demo')
        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0]['id'], 'DEMO_LISTITEMS')
        self.assertIn('item_id', nodes[0]['output_schema']['properties'])

    def test_03_loss_aware_signature_projection(self):
        nodes = [
            {
                'id': 'STRIPE_POSTREFUNDS', 'toolkit': 'stripe', 'method': 'POST', 'path': '/v1/refunds',
                'description': 'Create a refund for a charge',
                'input_schema': {'properties': {'charge': {'type': 'string'}, 'amount': {'type': 'integer'}}, 'required': ['charge']},
                'output_schema': {'properties': {'id': {'type': 'string'}, 'charge': {'type': 'string'}}},
                'source_format': 'openapi', 'source_digest': 'abc123',
            }
        ]
        proj = ingest.project_catalog(nodes)
        self.assertEqual(len(proj), 1)
        p = proj[0]
        self.assertTrue(p['mut'])
        self.assertIn('charge:string', p['req'])
        self.assertIn('charge', p['res'])
        self.assertEqual(p['ref'], 'openapi:abc123')

    def test_04_graph_dedup_and_invalid_edge_rejection(self):
        nodes = [
            {'id': 'A', 'toolkit': 't1'},
            {'id': 'B', 'toolkit': 't2'},
        ]
        g = ActionGraph(nodes, [
            {'from': 'A', 'to': 'B', 'type': 'cross_platform_identity', 'field': 'email', 'evidence': 'email match', 'certainty': 'confirmed'},
            {'from': 'A', 'to': 'B', 'type': 'cross_platform_identity', 'field': 'email', 'evidence': 'duplicate', 'certainty': 'confirmed'},
            {'from': 'A', 'to': 'MISSING', 'type': 'data_dependency', 'field': 'x', 'evidence': 'bad'},
            {'from': 'A', 'to': 'A', 'type': 'data_dependency', 'field': 'x', 'evidence': 'self-loop'},
        ])
        self.assertEqual(len(g.edges), 1)
        self.assertTrue(g.edges[0]['cross_toolkit'])

    def test_05_planner_closure_and_sandbox_pass(self):
        nodes = [
            {'id': 'A_LIST', 'toolkit': 'a', 'description': 'List items', 'input_schema': {'properties': {}, 'required': []}, 'output_schema': {'properties': {'item_id': {'type': 'string'}}}},
            {'id': 'A_UPDATE', 'toolkit': 'a', 'description': 'Update item', 'input_schema': {'properties': {'item_id': {'type': 'string'}}, 'required': ['item_id']}, 'output_schema': {'properties': {}}},
        ]
        g = ActionGraph(nodes, [
            {'from': 'A_LIST', 'to': 'A_UPDATE', 'type': 'data_dependency', 'field': 'item_id', 'certainty': 'confirmed', 'evidence': 'List returns item_id'},
        ])
        plan = planner.plan_workflow(g, 'Update item')
        self.assertEqual(plan['ordered_steps'], ['A_LIST', 'A_UPDATE'])
        sim_unverified = sandbox.simulate_plan(g, plan['ordered_steps'])
        self.assertEqual(sim_unverified['overall_status'], 'UNVERIFIED_OBJECTIVE')
        self.assertFalse(sim_unverified['pass'])
        sim = sandbox.simulate_plan(g, plan['ordered_steps'], expected_milestones={'update': ['A_UPDATE']}, expected_prereqs=[])
        self.assertEqual(sim['overall_status'], 'COMPLETED_OBJECTIVE')
        self.assertTrue(sim['pass'])

    def test_06_sandbox_blocks_missing_prerequisite(self):
        nodes = [
            {'id': 'SLACK_JOIN', 'toolkit': 'slack', 'description': 'Join channel', 'input_schema': {'properties': {'channel': {'type': 'string'}}, 'required': ['channel']}, 'output_schema': {'properties': {'channel_membership': {'type': 'boolean'}}}},
            {'id': 'SLACK_POST', 'toolkit': 'slack', 'description': 'Post message', 'input_schema': {'properties': {'channel': {'type': 'string'}, 'text': {'type': 'string'}}, 'required': ['channel', 'text']}, 'output_schema': {'properties': {'ts': {'type': 'string'}}}},
        ]
        g = ActionGraph(nodes, [
            {'from': 'SLACK_JOIN', 'to': 'SLACK_POST', 'type': 'permission_state_prerequisite', 'field': 'channel_membership', 'certainty': 'confirmed', 'evidence': 'Must join channel'},
        ])
        sim = sandbox.simulate_plan(g, ['SLACK_POST'], initial_context={'channel': 'C1', 'text': 'hi'})
        self.assertFalse(sim['pass'])
        self.assertEqual(sim['trace'][0]['status'], 'BLOCKED')

    def test_07_planner_missing_input_detection(self):
        nodes = [
            {'id': 'GH_MERGE', 'toolkit': 'github', 'description': 'Merge pull request', 'input_schema': {'properties': {'owner': {'type': 'string'}, 'pull_number': {'type': 'integer'}}, 'required': ['owner', 'pull_number']}, 'output_schema': {'properties': {}}},
        ]
        g = ActionGraph(nodes, [])
        plan = planner.plan_workflow(g, 'Merge pull request', known_inputs={'owner': 'acme'})
        self.assertEqual(len(plan['missing_inputs']), 1)
        self.assertEqual(plan['missing_inputs'][0]['parameter'], 'pull_number')

    def test_08_deterministic_compiler_no_false_bare_id(self):
        nodes = [
            {'id': 'JIRA_LIST_COMMENTS', 'toolkit': 'jira', 'input_schema': {'properties': {}}, 'output_schema': {'properties': {'id': {'type': 'string'}}}},
            {'id': 'JIRA_UPDATE_ISSUE', 'toolkit': 'jira', 'input_schema': {'properties': {'id': {'type': 'string'}, 'issue_id': {'type': 'string'}}}, 'output_schema': {'properties': {}}},
        ]
        g = compiler.compile_deterministic(nodes)
        self.assertEqual(len(g.edges), 0)

    def test_09_multi_service_2376_tool_ingestion(self):
        base = Path(__file__).resolve().parent.parent / 'benchmark' / 'action_atlas' / 'raw'
        stripe = ingest.ingest_file(base / 'stripe_openapi.json', 'stripe')
        pagerduty = ingest.ingest_file(base / 'pagerduty_openapi.json', 'pagerduty')
        twilio = ingest.ingest_file(base / 'twilio_openapi.json', 'twilio')
        self.assertGreater(len(stripe) + len(pagerduty) + len(twilio), 1200)

    def test_10_http_server_endpoints_integration(self):
        srv = Path(__file__).resolve().parent / 'server.py'
        p = subprocess.Popen([sys.executable, str(srv), '18766'])
        try:
            time.sleep(1.5)
            g = json.loads(urllib.request.urlopen('http://127.0.0.1:18766/api/graph').read())
            self.assertIn('nodes', g)
            self.assertIn('edges', g)
            b = json.loads(urllib.request.urlopen('http://127.0.0.1:18766/api/benchmarks').read())
            self.assertIn('runs', b)
        finally:
            p.terminate()
            p.wait()

    def test_11_coverage_ledger_distinguishes_stages(self):
        nodes = [
            {'id': 'A', 'toolkit': 't1'},
            {'id': 'B', 'toolkit': 't2'},
            {'id': 'C', 'toolkit': 't2'},
        ]
        g = ActionGraph(nodes, [
            {'from': 'A', 'to': 'B', 'type': 'cross_platform_identity', 'field': 'email', 'evidence': 'email match', 'certainty': 'inferred', 'source_mechanism': 'savant_targeted'},
            {'from': 'B', 'to': 'C', 'type': 'data_dependency', 'field': 'id', 'evidence': '', 'certainty': 'uncertain', 'source_mechanism': 'deterministic_schema'},
        ])
        ledger = g.coverage_ledger(inspected_ids={'A', 'B'})
        self.assertEqual(ledger['tools_ingested'], 3)
        self.assertEqual(ledger['targets_assigned'], 2)
        self.assertEqual(ledger['tools_inspected'], 3)
        self.assertEqual(ledger['tools_not_yet_inspected'], 0)
        self.assertEqual(ledger['tools_compiled'], 3)
        self.assertEqual(ledger['edges_by_mechanism']['savant_targeted'], 1)
        self.assertEqual(ledger['edges_by_mechanism']['deterministic_schema'], 1)

    def test_12_unavailable_toolkit_refuses_unrelated_fallback(self):
        jgs = ActionGraph([
            {'id': 'JIRA_LIST_ISSUES', 'toolkit': 'jira', 'description': 'List issues', 'input_schema': {'properties': {}}, 'output_schema': {'properties': {}}},
            {'id': 'SLACK_CHAT_POSTMESSAGE', 'toolkit': 'slack', 'description': 'Post message', 'input_schema': {'properties': {}}, 'output_schema': {'properties': {}}},
        ], [])
        goal = 'List Stripe charges, refund a charge, create a PagerDuty incident, and send a Twilio SMS.'
        plan = planner.plan_workflow(jgs, goal)
        self.assertEqual(plan['contract_status'], 'UNAVAILABLE_SERVICES')
        self.assertEqual(plan['ordered_steps'], [])
        self.assertIn('stripe', plan['missing_services'])
        sim = sandbox.simulate_plan(jgs, plan['ordered_steps'], contract=plan['objective_contract'])
        self.assertEqual(sim['overall_status'], 'UNAVAILABLE_SERVICES')
        self.assertFalse(sim['pass'])

    def test_13_missing_milestone_and_missing_param_fail_honestly(self):
        g = ActionGraph([
            {'id': 'A_LIST', 'toolkit': 'a', 'description': 'List', 'input_schema': {'properties': {}}, 'output_schema': {'properties': {}}},
            {'id': 'A_UPDATE', 'toolkit': 'a', 'description': 'Update', 'input_schema': {'properties': {'item_id': {'type': 'string'}}, 'required': ['item_id']}, 'output_schema': {'properties': {}}},
        ], [])
        sim_miss_ms = sandbox.simulate_plan(g, ['A_LIST'], expected_milestones={'list': ['A_LIST'], 'update': ['A_UPDATE']}, expected_prereqs=[])
        self.assertEqual(sim_miss_ms['overall_status'], 'INCOMPLETE_PLAN')
        self.assertFalse(sim_miss_ms['pass'])

        sim_miss_param = sandbox.simulate_plan(g, ['A_UPDATE'], expected_milestones={'update': ['A_UPDATE']}, expected_prereqs=[])
        self.assertEqual(sim_miss_param['overall_status'], 'BLOCKED_PLAN')
        self.assertFalse(sim_miss_param['required_params_available'])
        self.assertEqual(sim_miss_param['missing_bindings'][0]['parameter'], 'item_id')

    def test_14_bare_id_isolation_and_uncertain_edge_rejection(self):
        g = ActionGraph([
            {'id': 'SVC1_GET', 'toolkit': 'svc1', 'input_schema': {'properties': {}}, 'output_schema': {'properties': {'id': {'type': 'string'}}}},
            {'id': 'SVC2_UPDATE', 'toolkit': 'svc2', 'input_schema': {'properties': {'id': {'type': 'string'}}, 'required': ['id']}, 'output_schema': {'properties': {}}},
        ], [
            {'from': 'SVC1_GET', 'to': 'SVC2_UPDATE', 'type': 'data_dependency', 'field': 'id', 'certainty': 'uncertain', 'evidence': ''},
        ])
        self.assertFalse(g.is_executable_edge(g.edges[0]))
        sim = sandbox.simulate_plan(g, ['SVC1_GET', 'SVC2_UPDATE'], expected_milestones={'u': ['SVC2_UPDATE']}, expected_prereqs=[])
        self.assertEqual(sim['overall_status'], 'BLOCKED_PLAN')
        self.assertEqual(len(sim['unsupported_bindings']), 1)

    def test_15_missing_authorization_blocks_refund(self):
        g = ActionGraph([
            {'id': 'STRIPE_POSTREFUNDS', 'toolkit': 'stripe', 'input_schema': {'properties': {'charge': {'type': 'string'}}, 'required': ['charge']}, 'output_schema': {'properties': {}}},
        ], [])
        sim = sandbox.simulate_plan(
            g, ['STRIPE_POSTREFUNDS'],
            initial_context={'charge': 'ch_123'},
            authorizations={'refund_approval': False},
            expected_milestones={'refund': ['STRIPE_POSTREFUNDS']},
            expected_prereqs=[],
        )
        self.assertEqual(sim['overall_status'], 'BLOCKED_PLAN')
        self.assertEqual(sim['missing_authorizations'][0]['authorization'], 'refund_approval')

    def test_16_dependency_cycle_detection(self):
        g = ActionGraph([
            {'id': 'A', 'toolkit': 't', 'description': 'Step A', 'input_schema': {'properties': {}}, 'output_schema': {'properties': {}}},
            {'id': 'B', 'toolkit': 't', 'description': 'Step B', 'input_schema': {'properties': {}}, 'output_schema': {'properties': {}}},
        ], [
            {'from': 'A', 'to': 'B', 'type': 'conditional_prerequisite', 'field': 'ok', 'certainty': 'confirmed', 'evidence': 'A->B'},
            {'from': 'B', 'to': 'A', 'type': 'conditional_prerequisite', 'field': 'ok', 'certainty': 'confirmed', 'evidence': 'B->A'},
        ])
        plan = planner.plan_workflow(g, 'Step A', seed_override=['A', 'B'])
        self.assertFalse(plan['dag_valid'])
        self.assertTrue(len(plan['cycle_detected']) >= 2)
        sim = sandbox.simulate_plan(g, plan['ordered_steps'], cycle_detected=plan['cycle_detected'])
        self.assertEqual(sim['overall_status'], 'CYCLE_DETECTED')

    def test_17_default_global_graph_and_missing_artifact_error(self):
        from graph import DEFAULT_GRAPH_ID, load_registered_graph
        self.assertEqual(DEFAULT_GRAPH_ID, 'atlas_global_1m')
        g = load_registered_graph('atlas_global_1m')
        self.assertEqual(len(g.nodes_by_id), 2376)
        with self.assertRaises(KeyError):
            load_registered_graph('nonexistent_graph')

    def test_18_custom_catalog_isolation_and_malformed_errors(self):
        import server
        with self.assertRaises(ValueError):
            ingest.ingest_payload('{"not_valid": true}')
        custom_mcp = {
            'tools': [
                {'name': 'list_invoices', 'description': 'List billing invoices', 'inputSchema': {'type': 'object', 'properties': {}}, 'outputSchema': {'type': 'object', 'properties': {'invoice_id': {'type': 'string'}}}},
                {'name': 'approve_invoice', 'description': 'Approve billing invoice', 'inputSchema': {'type': 'object', 'properties': {'invoice_id': {'type': 'string'}}, 'required': ['invoice_id']}},
            ]
        }
        nodes = ingest.ingest_payload(custom_mcp, toolkit_name='acme_billing')
        cg = compiler.compile_deterministic(nodes)
        self.assertEqual(len(cg.nodes_by_id), 2)
        self.assertEqual(len(cg.edges), 1)
        row = server.normalize_benchmark_row('action_atlas_v2', 'flagship-full-1m', {'milestones_hit': 8, 'milestones_total': 8, 'sandbox_pass': True, 'sandbox_executed': 22, 'sandbox_total': 23}, {'usage': {'input_tokens': 1186118, 'output_tokens': 12602}, 'elapsed_s': 132.88})
        self.assertTrue(row['is_standalone_direct'])
        self.assertEqual(row['recall_display'], '8/8 milestones')

    def test_19_step_count_semantics_blocks_missing_input(self):
        g = ActionGraph([
            {'id': 'STEP_OK', 'toolkit': 't', 'input_schema': {'properties': {}, 'required': []}, 'output_schema': {'properties': {}}},
            {'id': 'STEP_MISS', 'toolkit': 't', 'input_schema': {'properties': {'req_x': {'type': 'string'}}, 'required': ['req_x']}, 'output_schema': {'properties': {}}},
        ], [])
        sim = sandbox.simulate_plan(g, ['STEP_OK', 'STEP_MISS'], expected_milestones={'m1': ['STEP_OK'], 'm2': ['STEP_MISS']}, expected_prereqs=[])
        self.assertEqual(sim['overall_status'], 'BLOCKED_PLAN')
        self.assertEqual(sim['steps_visited'], 2)
        self.assertEqual(sim['steps_attempted'], 2)
        self.assertEqual(sim['steps_blocked'], 1)
        self.assertEqual(sim['steps_successfully_simulated'], 1)
        self.assertEqual(sim['steps_executed'], 1)

    def test_20_propose_user_contract_and_endpoint(self):
        g = ActionGraph([
            {'id': 'GITHUB_LIST_PULL_REQUESTS', 'toolkit': 'github', 'description': 'List pull requests', 'input_schema': {'properties': {'owner': {'type': 'string'}}, 'required': ['owner']}, 'output_schema': {'properties': {}}},
            {'id': 'JIRA_LIST_PROJECTS', 'toolkit': 'jira', 'description': 'List projects', 'input_schema': {'properties': {'cloud_id': {'type': 'string'}}, 'required': ['cloud_id']}, 'output_schema': {'properties': {}}},
        ], [])
        c = planner.propose_user_contract(g, 'List GitHub pull requests and list Jira projects.')
        self.assertEqual(c['contract_provenance'], 'proposed_from_goal_clauses')
        self.assertEqual(c['required_services'], ['github', 'jira'])
        self.assertEqual(len(c['proposed_milestones']), 2)

    def test_21_nested_schema_paths_and_det_v2(self):
        schema = {
            'type': 'object',
            'properties': {
                'data': {'type': 'array', 'items': {'type': 'object', 'properties': {'charge_id': {'type': 'string'}}}},
            },
        }
        paths = ingest.extract_nested_schema_paths(schema)
        self.assertTrue(any(p['path'] == 'data' and p['is_array'] and p['requires_selection'] for p in paths))
        self.assertTrue(any(p['path'] == 'data[].charge_id' and p['is_resource_id'] for p in paths))
        nodes = [
            {'id': 'P_LIST', 'toolkit': 's', 'input_schema': {'properties': {}}, 'output_schema': schema},
            {'id': 'C_GET', 'toolkit': 's', 'input_schema': {'properties': {'charge_id': {'type': 'string'}}, 'required': ['charge_id']}, 'output_schema': {}},
        ]
        g2 = compiler.compile_deterministic_v2(nodes)
        self.assertEqual(len(g2.edges), 1)

    def test_22_ambiguous_array_selection_blocked_without_rule(self):
        nodes = [
            {'id': 'LIST_CHARGES', 'toolkit': 'stripe', 'input_schema': {'properties': {}}, 'output_schema': {'type': 'object', 'properties': {'data': {'type': 'array', 'items': {'type': 'object', 'properties': {'id': {'type': 'string'}}}}}}},
            {'id': 'REFUND_CHARGE', 'toolkit': 'stripe', 'input_schema': {'properties': {'charge': {'type': 'string'}}, 'required': ['charge']}, 'output_schema': {}},
        ]
        g = ActionGraph(nodes, [
            {'from': 'LIST_CHARGES', 'to': 'REFUND_CHARGE', 'type': 'data_dependency', 'field': 'data[].id->charge', 'transformation': 'extract_first_id', 'certainty': 'confirmed', 'evidence': 'charge list'},
        ])
        sim_blocked = sandbox.simulate_plan(g, ['LIST_CHARGES', 'REFUND_CHARGE'], expected_milestones={'r': ['REFUND_CHARGE']}, expected_prereqs=[])
        self.assertEqual(sim_blocked['overall_status'], 'BLOCKED_PLAN')
        self.assertIn('Ambiguous array selection', sim_blocked['unsupported_bindings'][0]['reason'])
        sim_ok = sandbox.simulate_plan(g, ['LIST_CHARGES', 'REFUND_CHARGE'], expected_milestones={'r': ['REFUND_CHARGE']}, expected_prereqs=[], selection_rules={'charge': 'explicit_user_pick'})
        self.assertEqual(sim_ok['overall_status'], 'COMPLETED_OBJECTIVE')

    def test_23_versioned_equivalence_evaluator_and_non_equiv_exclusion(self):
        g = ActionGraph([
            {'id': 'STRIPE_GETCHARGES', 'toolkit': 'stripe', 'input_schema': {}, 'output_schema': {}},
            {'id': 'STRIPE_POSTCHARGESCHARGEREFUNDS', 'toolkit': 'stripe', 'input_schema': {'properties': {'charge': {'type': 'string'}}, 'required': ['charge']}, 'output_schema': {}},
        ], [])
        sim = sandbox.simulate_plan(
            g, ['STRIPE_GETCHARGES', 'STRIPE_POSTCHARGESCHARGEREFUNDS'],
            initial_context={'charge': 'ch_1'},
            authorizations={'refund_approval': True},
            expected_milestones={'refund': ['STRIPE_POSTREFUNDS', 'STRIPE_POSTCHARGESCHARGEREFUNDS']},
            expected_prereqs=[[['STRIPE_GETCHARGES'], ['STRIPE_POSTREFUNDS']]],
            equivalence_rules=sandbox.EQUIVALENCE_REGISTRY_V1,
        )
        self.assertEqual(sim['prereqs_hit'], 0)
        self.assertEqual(sim['overall_status'], 'INCOMPLETE_PLAN')
        self.assertEqual(sim['equiv_prereqs_hit'], 1)
        self.assertEqual(sim['equiv_overall_status'], 'COMPLETED_OBJECTIVE')
        self.assertIn('STRIPE_POSTCHARGESCHARGEREFUND', sandbox.EQUIVALENCE_REGISTRY_V1['STRIPE_POSTREFUNDS']['non_equivalent_excluded'])

    def test_24_semantic_edge_causal_ablation_without_ranking_bonus(self):
        nodes = [
            {'id': 'TWILIO_CREATEQUEUE', 'toolkit': 'twilio', 'description': 'Create queue', 'input_schema': {'properties': {'FriendlyName': {'type': 'string'}}, 'required': ['FriendlyName']}, 'output_schema': {'properties': {'sid': {'type': 'string'}}}},
            {'id': 'TWILIO_LISTMEMBER', 'toolkit': 'twilio', 'description': 'List queue members', 'input_schema': {'properties': {'QueueSid': {'type': 'string'}}, 'required': ['QueueSid']}, 'output_schema': {}},
        ]
        edge = {'from': 'TWILIO_CREATEQUEUE', 'to': 'TWILIO_LISTMEMBER', 'type': 'data_dependency', 'field': 'QueueSid', 'transformation': 'passthrough', 'certainty': 'confirmed', 'evidence': ':sid', 'source_mechanism': 'savant_global_1m'}
        g_sav = ActionGraph(nodes, [edge])
        g_det = compiler.compile_deterministic(nodes)
        for gr, expected_status in [(g_det, 'BLOCKED_PLAN'), (g_sav, 'COMPLETED_OBJECTIVE')]:
            pl = planner.plan_workflow(gr, 'Create a Twilio queue and list members in that queue.', known_inputs={'FriendlyName': 'q1'}, expected_milestones={'c': ['TWILIO_CREATEQUEUE'], 'm': ['TWILIO_LISTMEMBER']}, expected_prereqs=[[['TWILIO_CREATEQUEUE'], ['TWILIO_LISTMEMBER']]], ranking_bonus=0.0)
            sm = sandbox.simulate_plan(gr, pl['ordered_steps'], initial_context={'FriendlyName': 'q1'}, expected_milestones={'c': ['TWILIO_CREATEQUEUE'], 'm': ['TWILIO_LISTMEMBER']}, expected_prereqs=[[['TWILIO_CREATEQUEUE'], ['TWILIO_LISTMEMBER']]], contract=pl['objective_contract'])
            self.assertEqual(sm['overall_status'], expected_status)

    def test_25_http_exclude_edges_non_mutating_s2(self):
        srv = Path(__file__).resolve().parent / 'server.py'
        p = subprocess.Popen([sys.executable, str(srv), '18767'])
        try:
            time.sleep(1.5)
            base = 'http://127.0.0.1:18767'
            payload = {
                'goal': 'Create a Twilio queue and list members in that queue.',
                'mode': 'offline',
                'ranking_bonus': 0.0,
                'known_inputs': {'FriendlyName': 'q1'},
                'org_config': {'AccountSid': 'AC123'},
                'expected_milestones': {'c': ['TWILIO_CREATEQUEUE'], 'm': ['TWILIO_LISTMEMBER']},
                'expected_prereqs': [[['TWILIO_CREATEQUEUE'], ['TWILIO_LISTMEMBER']]],
            }
            req1 = urllib.request.Request(f'{base}/api/plan', data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'}, method='POST')
            r1 = json.loads(urllib.request.urlopen(req1).read())
            self.assertEqual(r1['sandbox']['overall_status'], 'COMPLETED_OBJECTIVE')

            req2 = urllib.request.Request(f'{base}/api/plan', data=json.dumps({**payload, 'exclude_edges': [{'from': 'TWILIO_CREATEQUEUE', 'to': 'TWILIO_LISTMEMBER'}]}).encode(), headers={'Content-Type': 'application/json'}, method='POST')
            r2 = json.loads(urllib.request.urlopen(req2).read())
            self.assertEqual(r2['sandbox']['overall_status'], 'BLOCKED_PLAN')

            req3 = urllib.request.Request(f'{base}/api/plan', data=json.dumps(payload).encode(), headers={'Content-Type': 'application/json'}, method='POST')
            r3 = json.loads(urllib.request.urlopen(req3).read())
            self.assertEqual(r3['sandbox']['overall_status'], 'COMPLETED_OBJECTIVE')
        finally:
            p.terminate()
            p.wait()

    def test_26_http_static_ui_assets_served(self):
        srv = Path(__file__).resolve().parent / 'server.py'
        p = subprocess.Popen([sys.executable, str(srv), '18768'])
        try:
            time.sleep(1.5)
            css = urllib.request.urlopen('http://127.0.0.1:18768/styles/tokens.css').read().decode('utf-8')
            self.assertIn('--canvas: #f7f7f3', css)
            js = urllib.request.urlopen('http://127.0.0.1:18768/components/app.js').read().decode('utf-8')
            self.assertIn('hashchange', js)
        finally:
            p.terminate()
            p.wait()


if __name__ == '__main__':
    unittest.main()
