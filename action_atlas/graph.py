"""Typed ActionGraph artifact: validation, epistemic status, graph registry, and closure primitives."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
BENCH = ROOT.parent / 'benchmark'

VALID_EDGE_TYPES = {
    'data_dependency',
    'semantic_id_mapping',
    'cross_platform_identity',
    'cross_platform_semantic',
    'cross_platform_workflow',
    'conditional_prerequisite',
    'permission_state_prerequisite',
    'state_transition',
    'alternative_path',
    'verification',
    'compensation',
}

VALID_CERTAINTY = {'confirmed', 'inferred', 'uncertain'}
VALID_EPISTEMIC = {'documented_dependency', 'inferred_semantic', 'conditional_dependency', 'unverified', 'rejected'}


def classify_epistemic_status(edge: dict, src_node: dict | None = None, dst_node: dict | None = None) -> str:
    """Classify an edge into documented_dependency, inferred_semantic, conditional_dependency, unverified, or rejected."""
    if edge.get('epistemic_status') in VALID_EPISTEMIC:
        return edge['epistemic_status']
    if edge.get('validation_status') == 'rejected':
        return 'rejected'
    certainty = edge.get('certainty', 'inferred')
    evidence = (edge.get('evidence') or '').strip()
    etype = edge.get('type', 'data_dependency')
    cond = (edge.get('condition') or '').strip()
    if not evidence or certainty == 'uncertain':
        return 'unverified'
    if etype in {'conditional_prerequisite', 'permission_state_prerequisite'} or cond:
        return 'conditional_dependency'
    if edge.get('source_mechanism') == 'deterministic_schema':
        return 'documented_dependency'
    # Check if field/evidence is grounded in schema properties
    field = (edge.get('field') or '').split('->')[-1].lower()
    if src_node and dst_node and field:
        src_props = {k.lower() for k in ((src_node.get('output_schema') or {}).get('properties') or {}).keys()}
        dst_props = {k.lower() for k in ((dst_node.get('input_schema') or {}).get('properties') or {}).keys()}
        if field in src_props and field in dst_props and certainty == 'confirmed':
            return 'documented_dependency'
    return 'inferred_semantic'


class ActionGraph:
    def __init__(self, nodes: list[dict], edges: list[dict], metadata: dict | None = None):
        self.nodes_by_id: dict[str, dict] = {n['id']: n for n in nodes}
        self.edges: list[dict] = []
        self.rejected_edges: list[dict] = []
        self.metadata: dict[str, Any] = metadata or {}
        seen = set()
        for e in edges:
            norm = self._validate_and_normalize_edge(e)
            if norm is None:
                self.rejected_edges.append({**e, 'epistemic_status': 'rejected', 'reject_reason': 'invalid_or_self_loop_endpoints'})
                continue
            key = (norm['from'], norm['to'], norm['type'], norm.get('field', ''))
            if key not in seen:
                seen.add(key)
                self.edges.append(norm)

    def _validate_and_normalize_edge(self, e: dict) -> dict | None:
        src = e.get('from', '')
        dst = e.get('to', '')
        if src not in self.nodes_by_id or dst not in self.nodes_by_id or src == dst:
            return None
        etype = e.get('type', 'data_dependency')
        if etype not in VALID_EDGE_TYPES:
            etype = 'data_dependency'
        certainty = e.get('certainty', 'inferred')
        if certainty not in VALID_CERTAINTY:
            certainty = 'uncertain'
        evidence = e.get('evidence', '')
        validation_status = 'verified_endpoints'
        if not evidence:
            certainty = 'uncertain'
        src_node = self.nodes_by_id[src]
        dst_node = self.nodes_by_id[dst]
        norm = {
            'from': src,
            'to': dst,
            'type': etype,
            'field': e.get('field', ''),
            'transformation': e.get('transformation', ''),
            'condition': e.get('condition', ''),
            'certainty': certainty,
            'evidence': evidence,
            'validation_status': validation_status,
            'source_mechanism': e.get('source_mechanism', 'unknown'),
            'cross_toolkit': src_node.get('toolkit') != dst_node.get('toolkit'),
        }
        norm['epistemic_status'] = classify_epistemic_status(norm, src_node, dst_node)
        return norm

    def is_executable_edge(self, edge: dict) -> bool:
        """Uncertain, unverified, or rejected edges must never automatically become executable bindings."""
        if edge.get('certainty') == 'uncertain':
            return False
        if edge.get('epistemic_status') in {'unverified', 'rejected'}:
            return False
        return True

    def grounding_breakdown(self) -> dict:
        """Report semantic-edge grounding separately from deterministic and aggregate graph grounding."""
        det = [e for e in self.edges if e.get('source_mechanism') == 'deterministic_schema']
        sem = [e for e in self.edges if e.get('source_mechanism') != 'deterministic_schema']

        def _is_doc_grounded(e: dict) -> bool:
            ev = (e.get('evidence') or '').lower()
            fld = (e.get('field') or '').split('->')[-1].lower()
            src_n = self.nodes_by_id.get(e['from'], {})
            dst_n = self.nodes_by_id.get(e['to'], {})
            src_blob = json.dumps(src_n).lower()
            dst_blob = json.dumps(dst_n).lower()
            if not ev:
                return False
            if fld and (fld in src_blob and fld in dst_blob):
                return True
            if fld and '->' in (e.get('field') or ''):
                parts = [p.strip().lower() for p in e['field'].split('->')]
                if len(parts) == 2 and parts[0] in src_blob and parts[1] in dst_blob:
                    return True
            return False

        det_g = sum(1 for e in det if _is_doc_grounded(e))
        sem_g = sum(1 for e in sem if _is_doc_grounded(e))
        tot = len(self.edges)
        tot_g = det_g + sem_g
        by_epistemic = {st: sum(1 for e in self.edges if e.get('epistemic_status') == st) for st in sorted(VALID_EPISTEMIC)}
        by_epistemic['rejected'] = len(self.rejected_edges)
        return {
            'aggregate': {'grounded': tot_g, 'total': tot, 'rate': round(tot_g / tot, 3) if tot else 0.0},
            'semantic_only': {'grounded': sem_g, 'total': len(sem), 'rate': round(sem_g / len(sem), 3) if sem else 0.0},
            'deterministic_only': {'grounded': det_g, 'total': len(det), 'rate': round(det_g / len(det), 3) if det else 0.0},
            'by_epistemic_status': by_epistemic,
        }

    def coverage_ledger(
        self,
        inspected_ids: set[str] | None = None,
        compiled_ids: set[str] | None = None,
        validated_ids: set[str] | None = None,
    ) -> dict:
        all_ids = set(self.nodes_by_id.keys())
        connected = {e['from'] for e in self.edges} | {e['to'] for e in self.edges}
        uncertain_tools = {e['from'] for e in self.edges if e['certainty'] == 'uncertain'} | {
            e['to'] for e in self.edges if e['certainty'] == 'uncertain'
        }
        inspected = ((inspected_ids | connected) & all_ids) if inspected_ids is not None else all_ids
        compiled = (compiled_ids & all_ids) if compiled_ids is not None else connected
        validated = (validated_ids & all_ids) if validated_ids is not None else {
            e['from'] for e in self.edges if self.is_executable_edge(e) and e['evidence']
        } | {
            e['to'] for e in self.edges if self.is_executable_edge(e) and e['evidence']
        }
        return {
            'tools_ingested': len(all_ids),
            'tools_inspected': len(inspected),
            'targets_assigned': len(inspected_ids & all_ids) if inspected_ids is not None else len(all_ids),
            'tools_compiled': len(compiled),
            'tools_with_validated_dependencies': len(validated),
            'tools_with_uncertain_relationships': len(uncertain_tools),
            'tools_not_yet_inspected': len(all_ids - inspected),
            'edges_by_mechanism': {
                mech: sum(1 for e in self.edges if e.get('source_mechanism') == mech)
                for mech in sorted({e.get('source_mechanism', 'unknown') for e in self.edges})
            },
        }

    def closure(self, seed_ids: list[str], max_hops: int = 2) -> tuple[list[dict], list[dict]]:
        """Return all nodes and edges within max_hops upstream/downstream of seed_ids."""
        visited = {s for s in seed_ids if s in self.nodes_by_id}
        frontier = set(visited)
        for _ in range(max_hops):
            nxt = set()
            for e in self.edges:
                if e['to'] in frontier and e['from'] not in visited:
                    nxt.add(e['from'])
                if e['from'] in frontier and e['to'] not in visited:
                    nxt.add(e['to'])
            visited |= nxt
            frontier = nxt
            if not frontier:
                break
        sub_nodes = [self.nodes_by_id[nid] for nid in sorted(visited)]
        sub_edges = [e for e in self.edges if e['from'] in visited and e['to'] in visited]
        return sub_nodes, sub_edges

    def prerequisites_for(self, tool_id: str) -> list[dict]:
        return [e for e in self.edges if e['to'] == tool_id]

    def verifiers_for(self, tool_id: str) -> list[dict]:
        return [e for e in self.edges if e['from'] == tool_id and e['type'] == 'verification']

    def compensations_for(self, tool_id: str) -> list[dict]:
        return [e for e in self.edges if e['from'] == tool_id and e['type'] == 'compensation']

    def to_dict(self) -> dict:
        toolkits = sorted({n.get('toolkit', 'unknown') for n in self.nodes_by_id.values()})
        return {
            'metadata': {
                **self.metadata,
                'node_count': len(self.nodes_by_id),
                'edge_count': len(self.edges),
                'toolkits': toolkits,
                'toolkit_count': len(toolkits),
                'cross_toolkit_edge_count': sum(1 for e in self.edges if e['cross_toolkit']),
                'uncertain_edge_count': sum(1 for e in self.edges if e['certainty'] == 'uncertain'),
                'grounding_breakdown': self.grounding_breakdown(),
            },
            'nodes': list(self.nodes_by_id.values()),
            'edges': self.edges,
        }

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding='utf-8')

    @classmethod
    def load(cls, path: Path) -> 'ActionGraph':
        d = json.loads(path.read_text(encoding='utf-8'))
        return cls(d.get('nodes', []), d.get('edges', []), d.get('metadata', {}))


DEFAULT_GRAPH_ID = 'atlas_global_1m'

GRAPH_REGISTRY: dict[str, dict[str, Any]] = {
    'atlas_global_1m': {
        'id': 'atlas_global_1m',
        'name': 'Flagship Global 6-Service Graph (2,376 Tools)',
        'description': '1.19M-token Savant global compilation + deterministic schema graph across GitHub, Jira, Slack, Stripe, PagerDuty, and Twilio.',
        'path': BENCH / 'action_atlas_v2' / 'runs' / 'atlas-global-1m.graph.json',
        'is_default': True,
    },
    'jgs_hybrid': {
        'id': 'jgs_hybrid',
        'name': 'JGS 3-Service Hybrid Graph (284 Tools)',
        'description': 'Targeted hybrid compilation over Jira, GitHub, and Slack (638 deterministic + 122 Savant refinement edges).',
        'path': BENCH / 'action_atlas_v2' / 'runs' / 'jgs-hybrid-01.graph.json',
        'is_default': False,
    },
    'heldout_hybrid': {
        'id': 'heldout_hybrid',
        'name': 'Held-Out 3-Service Hybrid Graph (93 Tools)',
        'description': 'Targeted hybrid compilation over Stripe, PagerDuty, and Twilio.',
        'path': BENCH / 'action_atlas_v2' / 'runs' / 'heldout-hybrid-full-01.graph.json',
        'is_default': False,
    },
}


def list_registered_graphs() -> list[dict]:
    items = []
    for gid, spec in GRAPH_REGISTRY.items():
        p = spec['path']
        entry = {
            'id': gid,
            'name': spec['name'],
            'description': spec['description'],
            'is_default': spec['is_default'],
            'available': p.is_file(),
            'path': str(p),
        }
        if p.is_file():
            raw = json.loads(p.read_text(encoding='utf-8'))
            meta = raw.get('metadata') or {}
            nodes = raw.get('nodes') or []
            edges = raw.get('edges') or []
            entry['node_count'] = len(nodes)
            entry['edge_count'] = len(edges)
            entry['toolkits'] = sorted({n.get('toolkit', 'unknown') for n in nodes})
            entry['compiler'] = meta.get('compiler', 'unknown')
        items.append(entry)

    custom_dir = ROOT / 'artifacts' / 'custom'
    if custom_dir.is_dir():
        for p in sorted(custom_dir.glob('*.graph.json')):
            raw = json.loads(p.read_text(encoding='utf-8'))
            meta = raw.get('metadata') or {}
            nodes = raw.get('nodes') or []
            edges = raw.get('edges') or []
            items.append({
                'id': f'custom:{p.stem.replace(".graph", "")}',
                'name': meta.get('graph_name') or f'Custom: {p.stem}',
                'description': f'User-compiled custom graph ({meta.get("compiler", "unknown")})',
                'is_default': False,
                'available': True,
                'path': str(p),
                'node_count': len(nodes),
                'edge_count': len(edges),
                'toolkits': sorted({n.get('toolkit', 'unknown') for n in nodes}),
                'compiler': meta.get('compiler', 'unknown'),
            })
    return items


def load_registered_graph(graph_id: str = DEFAULT_GRAPH_ID) -> ActionGraph:
    """Load an explicitly named graph from the registry or custom artifacts; never silently substitute a smaller graph."""
    if graph_id.startswith('custom:'):
        slug = graph_id.split(':', 1)[1]
        p = ROOT / 'artifacts' / 'custom' / f'{slug}.graph.json'
        if not p.is_file():
            raise FileNotFoundError(f"Custom graph '{graph_id}' not found at {p}")
        g = ActionGraph.load(p)
        g.metadata.setdefault('graph_id', graph_id)
        return g
    if graph_id not in GRAPH_REGISTRY:
        raise KeyError(f"Unknown graph ID '{graph_id}'. Available: {sorted(GRAPH_REGISTRY.keys())}")
    spec = GRAPH_REGISTRY[graph_id]
    p = spec['path']
    if not p.is_file():
        raise FileNotFoundError(f"Registered graph '{graph_id}' ({spec['name']}) is missing at {p}")
    g = ActionGraph.load(p)
    g.metadata['graph_id'] = graph_id
    g.metadata['graph_name'] = spec['name']
    return g
