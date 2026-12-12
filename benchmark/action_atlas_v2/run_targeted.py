"""Priority 2 & 3: 5-Way Targeted Global-Context Comparison on 24 Independently Annotated Consumer Tools."""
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
from graph import ActionGraph
import run_v2
import semantic_audit


def get_target_consumer_tools(gt: dict) -> list[str]:
    targets = set()
    for rel in gt['positive_relations']:
        for _, dst in rel['pairs']:
            targets.add(dst)
    return sorted(targets)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--dataset', choices=['jgs_100k', 'heldout_100k'], default='jgs_100k')
    p.add_argument('--arm', choices=['targeted_full', 'targeted_ret', 'hybrid', 'hybrid_ret', 'jgs_chunk'], required=True)
    p.add_argument('--run-id', required=True)
    p.add_argument('--live-verified-free', type=Path, required=True)
    a = p.parse_args()

    sys.path.insert(0, str(ROOT.parent / 'action_atlas'))
    import run_action_atlas as v1
    v1.load_key_and_guard(a.live_verified_free)

    out_dir = ROOT / 'runs'
    out_dir.mkdir(parents=True, exist_ok=True)
    if a.dataset == 'jgs_100k':
        nodes = ingest.ingest_file(ROOT.parent / 'action_atlas' / 'catalogs' / 'catalog_100k.json')
        gt = json.loads((ROOT / 'gt_jgs.json').read_text(encoding='utf-8'))
        ret_budget = 120000
    else:
        nodes = json.loads((ROOT / 'catalogs' / 'catalog_heldout_100k.json').read_text(encoding='utf-8'))
        gt = json.loads((ROOT / 'gt_heldout.json').read_text(encoding='utf-8'))
        ret_budget = 110000
    target_ids = get_target_consumer_tools(gt)

    if a.arm == 'targeted_full':
        graph, stats = compiler.compile_targeted_batches(nodes, target_ids, out_dir, run_id=a.run_id, batch_size=12)
    elif a.arm == 'hybrid':
        graph, stats = compiler.compile_hybrid(nodes, target_ids, out_dir, run_id=a.run_id, batch_size=12)
    elif a.arm == 'hybrid_ret':
        det_graph = compiler.compile_deterministic(nodes)
        det_pairs = [(e['from'], e['to'], e['field']) for e in det_graph.edges if e['to'] in set(target_ids)]
        extra_ctx = (
            f"DETERMINISTIC SCHEMA CANDIDATES ALREADY FOUND ({len(det_pairs)} sample): "
            f"{json.dumps(det_pairs[:30])}\n"
            "Focus on: 1) non-obvious cross-platform mappings, 2) bare/semantic ID mappings missed by exact field matching, "
            "3) conditional & permission prerequisites, and 4) verification actions."
        )
        queries = [wf['goal'] for wf in gt['workflows']] + target_ids
        sel = run_v2.retrieve_nodes(nodes, queries, budget_bytes=ret_budget)
        sel_ids = {n['id'] for n in sel}
        for n in nodes:
            if n['id'] in target_ids and n['id'] not in sel_ids:
                sel.append(n)
                sel_ids.add(n['id'])
        sav_graph, stats = compiler.compile_targeted_batches(
            sel, target_ids, out_dir, run_id=a.run_id, batch_size=12,
            source_mechanism='savant_hybrid_retrieval', extra_context=extra_ctx,
        )
        merged = ActionGraph(nodes, det_graph.edges + sav_graph.edges, metadata={
            'compiler': 'hybrid_deterministic_plus_retrieval',
            'run_id': a.run_id,
            'retrieved_tools': len(sel),
            'deterministic_edge_count': len(det_graph.edges),
            'savant_edge_count': len(sav_graph.edges),
            'total_usage': sav_graph.metadata['total_usage'],
            'elapsed_s': sav_graph.metadata['elapsed_s'],
        })
        merged.metadata['coverage_ledger'] = merged.coverage_ledger(inspected_ids=sel_ids)
        graph = merged
    elif a.arm == 'targeted_ret':
        # Targeted retrieval: retrieve top tools matching target_ids + workflow goals
        queries = [wf['goal'] for wf in gt['workflows']] + target_ids
        sel = run_v2.retrieve_nodes(nodes, queries, budget_bytes=ret_budget)
        # Ensure all target_ids themselves are in sel so retrieval isn't trivially missing the target signature
        sel_ids = {n['id'] for n in sel}
        for n in nodes:
            if n['id'] in target_ids and n['id'] not in sel_ids:
                sel.append(n)
                sel_ids.add(n['id'])
        sub_graph, stats = compiler.compile_targeted_batches(
            sel, target_ids, out_dir, run_id=a.run_id, batch_size=12, source_mechanism='savant_targeted_retrieval'
        )
        # Project onto full node list for consistent scoring & coverage ledger
        graph = ActionGraph(nodes, sub_graph.edges, metadata={
            **sub_graph.metadata,
            'retrieved_tools': len(sel),
            'coverage_ledger': ActionGraph(nodes, sub_graph.edges).coverage_ledger(inspected_ids=sel_ids),
        })
    elif a.arm == 'jgs_chunk':
        chunks = [nodes[i:i + 60] for i in range(0, len(nodes), 60)]
        accum = []
        tot_in, tot_cached, tot_out, tot_reas, tot_t = 0, 0, 0, 0, 0.0
        for idx, ch in enumerate(chunks):
            r, _ = run_v2.run_compile_prompt(ch, gt, f'{a.run_id}_ch{idx}', out_dir, compiler._load_api_key(), max_edges=35)
            u = r.get('usage') or {}
            tot_in += u.get('input_tokens', 0)
            tot_cached += (u.get('input_tokens_details') or {}).get('cached_tokens', 0)
            tot_out += u.get('output_tokens', 0)
            tot_reas += (u.get('output_tokens_details') or {}).get('reasoning_tokens', 0)
            tot_t += r.get('elapsed_s', 0.0)
            if r.get('status') == 'completed':
                for e in json.loads(r['output']).get('edges', []):
                    e['source_mechanism'] = 'savant_chunk'
                    accum.append(e)
        sigs = [{'id': n['id'], 'tk': n['toolkit'], 'desc': n['description'][:60], 'req': (n.get('input_schema') or {}).get('required') or []} for n in nodes]
        transport = compiler._load_transport()
        transport.OUTPUT = out_dir
        link_prompt = f"Return JSON only. Given {len(sigs)} compact tool signatures, emit up to 45 cross-chunk and cross-platform edges in 'edges'.\nSIGNATURES:\n{json.dumps(sigs, separators=(',', ':'))}"
        r_link = transport.invoke(f'{a.run_id}_link', link_prompt, {'edges': compiler.COMPILER_PROPS['edges']}, compiler._load_api_key(), 30000, 660)
        u = r_link.get('usage') or {}
        tot_in += u.get('input_tokens', 0)
        tot_cached += (u.get('input_tokens_details') or {}).get('cached_tokens', 0)
        tot_out += u.get('output_tokens', 0)
        tot_reas += (u.get('output_tokens_details') or {}).get('reasoning_tokens', 0)
        tot_t += r_link.get('elapsed_s', 0.0)
        if r_link.get('status') == 'completed':
            for e in json.loads(r_link['output']).get('edges', []):
                e['source_mechanism'] = 'savant_global_linker'
                accum.append(e)
        graph = ActionGraph(nodes, accum, metadata={
            'compiler': 'chunk_plus_global_linker',
            'total_usage': {'input_tokens': tot_in, 'cached_tokens': tot_cached, 'output_tokens': tot_out, 'reasoning_tokens': tot_reas},
            'elapsed_s': round(tot_t, 3),
        })
        graph.metadata['coverage_ledger'] = graph.coverage_ledger(inspected_ids={n['id'] for n in nodes})
        stats = {'metadata': graph.metadata}

    sc = run_v2.score_v2(graph, gt)
    audit = semantic_audit.audit_graph(graph, gt.get('negative_traps', []))
    sc['semantic_audit'] = {k: v for k, v in audit.items() if k != 'flagged_sample'}
    sc['coverage_ledger'] = graph.metadata.get('coverage_ledger')
    sc['target_count'] = len(target_ids)
    graph.save(out_dir / f'{a.run_id}.graph.json')
    (out_dir / f'{a.run_id}.score.json').write_text(json.dumps(sc, indent=2), encoding='utf-8')
    (out_dir / f'{a.run_id}.json').write_text(json.dumps({
        'label': a.run_id, 'status': 'completed',
        'usage': graph.metadata.get('total_usage'), 'elapsed_s': graph.metadata.get('elapsed_s'),
        'metadata': graph.metadata,
    }, indent=2), encoding='utf-8')
    print(json.dumps({
        'run_id': a.run_id,
        'usage': graph.metadata.get('total_usage'),
        'elapsed_s': graph.metadata.get('elapsed_s'),
        'equiv_recall': sc['equiv_recall'],
        'cross_toolkit_recall': sc['cross_toolkit_recall'],
        'false_traps': sc['false_edge_traps_triggered'],
        'workflow_passes': f"{sc['workflow_passes']}/{sc['workflow_total']}",
        'doc_grounded_rate': audit['doc_grounded_rate'],
        'structural_validity_rate': audit['structural_validity_rate'],
        'coverage_ledger': sc['coverage_ledger'],
    }, indent=2))


if __name__ == '__main__':
    main()
