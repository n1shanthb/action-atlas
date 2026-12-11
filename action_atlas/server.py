"""Local HTTP server for Action Atlas prototype UI (zero external dependencies)."""
from __future__ import annotations
import http.server
import json
import socketserver
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
BENCH = ROOT.parent / 'benchmark'
sys.path.insert(0, str(ROOT))

import ingest
import compiler
import planner
import sandbox
from graph import ActionGraph

DEFAULT_GRAPH_PATH = ROOT / 'artifacts' / 'default_graph.json'


def load_or_build_default_graph() -> ActionGraph:
    hybrid_jgs = BENCH / 'action_atlas_v2' / 'runs' / 'jgs-hybrid-01.graph.json'
    for candidate in (hybrid_jgs, ROOT / 'artifacts' / 'graph_2376.json', DEFAULT_GRAPH_PATH):
        if candidate.is_file():
            return ActionGraph.load(candidate)
    # Build from the 50K multi-service catalog + Savant-compiled edges if available, else deterministic
    cat_path = BENCH / 'action_atlas' / 'catalogs' / 'catalog_50k.json'
    nodes = ingest.ingest_file(cat_path) if cat_path.is_file() else []
    savant_run = BENCH / 'action_atlas' / 'runs' / 'full-50k.json'
    if savant_run.is_file() and nodes:
        d = json.loads(savant_run.read_text(encoding='utf-8'))
        edges = json.loads(d.get('output', '{}')).get('edges', [])
        for e in edges:
            e.setdefault('certainty', 'inferred')
            e.setdefault('evidence', 'Compiled by subq-savant-1.4 from full 50K catalog')
        g = ActionGraph(nodes, edges, metadata={'compiler': 'subq-savant-1.4', 'source': 'catalog_50k.json'})
    else:
        g = compiler.compile_deterministic(nodes)
    g.save(DEFAULT_GRAPH_PATH)
    return g


CURRENT_GRAPH: ActionGraph = load_or_build_default_graph()


def collect_benchmark_results() -> list[dict]:
    rows = []
    for folder in (BENCH / 'action_atlas_v2' / 'runs', BENCH / 'action_atlas' / 'runs'):
        if not folder.is_dir():
            continue
        for score_file in sorted(folder.glob('*.score.json')):
            run_id = score_file.stem.replace('.score', '')
            run_file = folder / f'{run_id}.json'
            score = json.loads(score_file.read_text(encoding='utf-8'))
            meta = json.loads(run_file.read_text(encoding='utf-8')) if run_file.is_file() else {}
            usage = meta.get('usage') or {}
            rows.append({
                'suite': folder.parent.name,
                'run_id': run_id,
                'status': meta.get('status', 'completed'),
                'input_tokens': usage.get('input_tokens', 0),
                'output_tokens': usage.get('output_tokens', 0),
                'reasoning_tokens': (usage.get('output_tokens_details') or {}).get('reasoning_tokens', usage.get('reasoning_tokens', 0)),
                'elapsed_s': meta.get('elapsed_s', 0),
                'score': score,
            })
    return rows


class AtlasHandler(http.server.BaseHTTPRequestHandler):
    def _send_json(self, obj, code=200):
        body = json.dumps(obj).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ('/', '/index.html'):
            html = (ROOT / 'ui' / 'index.html').read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if parsed.path == '/api/graph':
            self._send_json(CURRENT_GRAPH.to_dict())
            return
        if parsed.path == '/api/benchmarks':
            self._send_json({'runs': collect_benchmark_results()})
            return
        if parsed.path == '/api/catalogs':
            avail = []
            for p in sorted((BENCH / 'action_atlas' / 'catalogs').glob('*.json')):
                avail.append({'name': p.name, 'bytes': p.stat().st_size, 'path': str(p)})
            self._send_json({'catalogs': avail})
            return
        self.send_error(404)

    def do_POST(self):
        global CURRENT_GRAPH
        length = int(self.headers.get('Content-Length', 0))
        raw = self.rfile.read(length).decode('utf-8') if length else '{}'
        data = json.loads(raw)
        parsed = urlparse(self.path)

        if parsed.path == '/api/ingest':
            try:
                if 'catalog_name' in data:
                    p = BENCH / 'action_atlas' / 'catalogs' / Path(data['catalog_name']).name
                    nodes = ingest.ingest_file(p)
                else:
                    nodes = ingest.ingest_payload(data.get('payload'), toolkit_name=data.get('toolkit', 'custom'))
                mode = data.get('mode', 'deterministic')
                if mode == 'savant':
                    CURRENT_GRAPH, _ = compiler.compile_with_savant(nodes, ROOT / 'artifacts' / 'runs', run_id=data.get('run_id', 'ui-compile'))
                else:
                    CURRENT_GRAPH = compiler.compile_deterministic(nodes)
                CURRENT_GRAPH.save(DEFAULT_GRAPH_PATH)
                self._send_json(CURRENT_GRAPH.to_dict())
            except Exception as e:
                self._send_json({'error': str(e)}, code=400)
            return

        if parsed.path == '/api/plan':
            goal = data.get('goal', '')
            known = data.get('known_inputs') or {}
            plan = planner.plan_workflow(CURRENT_GRAPH, goal, known_inputs=known)
            sim = sandbox.simulate_plan(CURRENT_GRAPH, plan['ordered_steps'], initial_context=known)
            self._send_json({'plan': plan, 'sandbox': sim})
            return

        self.send_error(404)

    def log_message(self, format, *args):
        pass


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    with socketserver.ThreadingTCPServer(('127.0.0.1', port), AtlasHandler) as httpd:
        print(f'Action Atlas UI running at http://127.0.0.1:{port}', flush=True)
        httpd.serve_forever()


if __name__ == '__main__':
    main()
