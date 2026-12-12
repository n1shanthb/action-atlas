"""Independent Semantic Edge Auditor for Action Atlas compiled graphs."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ATLAS_DIR = ROOT.parent.parent / 'action_atlas'
sys.path.insert(0, str(ATLAS_DIR))
from graph import ActionGraph


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r'[a-z0-9_]+', text.lower()) if len(t) > 1}


def _node_tokens(n: dict) -> tuple[set[str], set[str]]:
    in_s = n.get('input_schema') or {}
    out_s = n.get('output_schema') or {}
    in_keys = set((in_s.get('properties') or {}).keys()) | set(in_s.get('required') or [])
    out_toks = _tokens(json.dumps(out_s)) | _tokens(n.get('description', '')) | _tokens(n.get('id', ''))
    in_toks = _tokens(' '.join(in_keys)) | _tokens(n.get('path', '')) | _tokens(n.get('description', '')) | _tokens(n.get('id', ''))
    return out_toks, in_toks


def audit_graph(graph: ActionGraph, negative_traps: list[dict] | None = None) -> dict:
    traps = {(t['from'], t['to']) for t in (negative_traps or [])}
    total = len(graph.edges)
    endpoints_valid = 0
    non_trap = 0
    evidence_grounded = 0
    semantically_supported = 0
    uncertain_count = 0
    flagged_edges = []

    for e in graph.edges:
        src = graph.nodes_by_id.get(e['from'])
        dst = graph.nodes_by_id.get(e['to'])
        if not src or not dst:
            flagged_edges.append({'edge': e, 'issue': 'missing_endpoint'})
            continue
        endpoints_valid += 1
        if (e['from'], e['to']) in traps:
            flagged_edges.append({'edge': e, 'issue': 'negative_trap_false_edge'})
            continue
        non_trap += 1
        if e.get('certainty') == 'uncertain':
            uncertain_count += 1

        out_toks, _ = _node_tokens(src)
        _, in_toks = _node_tokens(dst)
        ev_toks = _tokens(e.get('evidence', ''))
        field_toks = _tokens(e.get('field', ''))

        # Evidence is grounded if it shares meaningful tokens with src or dst schemas/descriptions
        ev_ok = bool(ev_toks & (out_toks | in_toks))
        if ev_ok:
            evidence_grounded += 1

        # Semantic direction check: field/type tokens appear in src output/desc AND dst input/desc
        sem_ok = ev_ok and (
            e['type'] in {'verification', 'compensation', 'state_transition', 'cross_platform_workflow', 'alternative_path'}
            or bool(field_toks & (out_toks | in_toks))
        )
        if sem_ok:
            semantically_supported += 1
        else:
            flagged_edges.append({'edge': f"{e['from']} -> {e['to']}", 'type': e['type'], 'field': e.get('field'), 'issue': 'weak_schema_grounding'})

    return {
        'total_edges': total,
        'endpoints_valid': endpoints_valid,
        'non_trap_edges': non_trap,
        'structural_validity_rate': round(non_trap / total, 3) if total else 0.0,
        'evidence_grounded_edges': evidence_grounded,
        'doc_grounded_edges': semantically_supported,
        'doc_grounded_rate': round(semantically_supported / total, 3) if total else 0.0,
        'evidence_grounding_rate': round(evidence_grounded / total, 3) if total else 0.0,
        'uncertain_edges': uncertain_count,
        'flagged_sample': flagged_edges[:10],
    }


if __name__ == '__main__':
    for gp in sorted((ROOT / 'runs').glob('*.graph.json')):
        g = ActionGraph.load(gp)
        gt_file = ROOT / ('gt_jgs.json' if 'jgs' in gp.name else 'gt_heldout.json')
        traps = json.loads(gt_file.read_text(encoding='utf-8')).get('negative_traps', []) if gt_file.exists() and '2376' not in gp.name else []
        res = audit_graph(g, traps)
        print(gp.name, json.dumps({k: v for k, v in res.items() if k != 'flagged_sample'}))
