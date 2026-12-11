"""Typed ActionGraph artifact: validation, dependency closure, and query primitives."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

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


class ActionGraph:
    def __init__(self, nodes: list[dict], edges: list[dict], metadata: dict | None = None):
        self.nodes_by_id: dict[str, dict] = {n['id']: n for n in nodes}
        self.edges: list[dict] = []
        self.metadata: dict[str, Any] = metadata or {}
        seen = set()
        for e in edges:
            norm = self._validate_and_normalize_edge(e)
            if norm is None:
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
        validation_status = 'verified_endpoints' if (src in self.nodes_by_id and dst in self.nodes_by_id) else 'unverified'
        if not evidence:
            certainty = 'uncertain'
        return {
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
            'cross_toolkit': self.nodes_by_id[src].get('toolkit') != self.nodes_by_id[dst].get('toolkit'),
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
            e['from'] for e in self.edges if e['certainty'] != 'uncertain' and e['evidence']
        } | {
            e['to'] for e in self.edges if e['certainty'] != 'uncertain' and e['evidence']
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
        return {
            'metadata': {
                **self.metadata,
                'node_count': len(self.nodes_by_id),
                'edge_count': len(self.edges),
                'cross_toolkit_edge_count': sum(1 for e in self.edges if e['cross_toolkit']),
                'uncertain_edge_count': sum(1 for e in self.edges if e['certainty'] == 'uncertain'),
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
