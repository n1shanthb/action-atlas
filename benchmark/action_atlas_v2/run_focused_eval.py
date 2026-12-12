"""Run Priority 1 & 2 Focused-Output Global Compilation on JGS 100K and the 2,376-tool 6-service stack."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ATLAS_DIR = ROOT.parent.parent / 'action_atlas'
sys.path.insert(0, str(ATLAS_DIR))
sys.path.insert(0, str(ROOT))

import ingest
import compiler
import run_v2


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--target', choices=['jgs_100k', 'full_2376'], required=True)
    p.add_argument('--run-id', required=True)
    p.add_argument('--live-verified-free', type=Path, required=True)
    a = p.parse_args()

    # Validate free window first
    sys.path.insert(0, str(ROOT.parent / 'action_atlas'))
    import run_action_atlas as v1
    v1.load_key_and_guard(a.live_verified_free)

    out_dir = ROOT / 'runs'
    out_dir.mkdir(parents=True, exist_ok=True)

    if a.target == 'jgs_100k':
        nodes = ingest.ingest_file(ROOT.parent / 'action_atlas' / 'catalogs' / 'catalog_100k.json')
        gt = json.loads((ROOT / 'gt_jgs.json').read_text(encoding='utf-8'))
        graph, stats = compiler.compile_focused_passes(nodes, out_dir, run_id=a.run_id, use_projection=True)
        sc = run_v2.score_v2(graph, gt)
        sc['metadata'] = graph.metadata
        graph.save(out_dir / f'{a.run_id}.graph.json')
        (out_dir / f'{a.run_id}.score.json').write_text(json.dumps(sc, indent=2), encoding='utf-8')
        (out_dir / f'{a.run_id}.json').write_text(json.dumps({
            'label': a.run_id, 'status': 'completed',
            'usage': graph.metadata['total_usage'], 'elapsed_s': graph.metadata['elapsed_s'],
            'passes': stats['passes'],
        }, indent=2), encoding='utf-8')
        print(json.dumps({'run_id': a.run_id, 'total_usage': graph.metadata['total_usage'], 'compilation_coverage': graph.metadata['compilation_coverage'], **{k: v for k, v in sc.items() if k not in ('workflow_details', 'metadata')}}, indent=2))
    else:
        nodes = json.loads((ROOT / 'catalogs' / 'catalog_2376_full.json').read_text(encoding='utf-8'))
        graph, stats = compiler.compile_focused_passes(nodes, out_dir, run_id=a.run_id, use_projection=True)
        graph.save(out_dir / f'{a.run_id}.graph.json')
        # Save as the default UI graph too so the Competition UI showcases the real 2,376-tool compiled graph!
        graph.save(ATLAS_DIR / 'artifacts' / 'graph_2376.json')
        (out_dir / f'{a.run_id}.json').write_text(json.dumps({
            'label': a.run_id, 'status': 'completed',
            'usage': graph.metadata['total_usage'], 'elapsed_s': graph.metadata['elapsed_s'],
            'passes': stats['passes'],
            'node_count': len(graph.nodes_by_id),
            'edge_count': len(graph.edges),
            'cross_toolkit_edge_count': sum(1 for e in graph.edges if e['cross_toolkit']),
            'compiled_connected_tools': graph.metadata['compiled_connected_tools'],
            'compilation_coverage': graph.metadata['compilation_coverage'],
        }, indent=2), encoding='utf-8')
        print(json.dumps(graph.metadata, indent=2))


if __name__ == '__main__':
    main()
