export const state = {
  view: 'landing',
  graphs: [],
  activeGraphId: 'atlas_global_1m',
  graph: { nodes: [], edges: [], metadata: {} },
  catalogs: [],
  benchmarks: null,
  apiKey: '',
  selectedCluster: '',
  selectedNodeId: null,
  selectedToolId: null,
  lastContract: null,
  lastPlanRes: null,
  settingsOpen: false,
};

export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

export async function loadInitialData() {
  const [graphsRes, catsRes, graphRes, benchRes] = await Promise.all([
    fetch('/api/graphs').then(r => r.json()),
    fetch('/api/catalogs').then(r => r.json()),
    fetch('/api/graph').then(r => r.json()),
    fetch('/api/benchmarks').then(r => r.json()),
  ]);
  state.graphs = graphsRes.graphs || [];
  state.activeGraphId = graphsRes.active_graph_id || 'atlas_global_1m';
  state.catalogs = catsRes.catalogs || [];
  state.graph = graphRes;
  state.benchmarks = benchRes;
}

export async function selectGraph(graphId) {
  const res = await fetch('/api/graphs/select', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ graph_id: graphId }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || 'Failed to select graph');
  state.activeGraphId = data.active_graph_id;
  state.graph = data.graph;
  state.selectedCluster = '';
  state.selectedNodeId = null;
  state.selectedToolId = null;
  state.lastContract = null;
  state.lastPlanRes = null;
  const graphsRes = await fetch('/api/graphs').then(r => r.json());
  state.graphs = graphsRes.graphs || [];
}
