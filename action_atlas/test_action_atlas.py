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
        sim = sandbox.simulate_plan(g, plan['ordered_steps'])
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


if __name__ == '__main__':
    unittest.main()
