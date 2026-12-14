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
  catSearch: '',
  catTk: '',
  catPage: 0,
  atlasSearch: '',
  atlasEdgeType: '',
  atlasEpistemic: '',
  lastContract: null,
  lastPlanRes: null,
  s2LiveResult: null,
  requestSeq: 0,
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
  state.catSearch = '';
  state.catTk = '';
  state.catPage = 0;
  state.atlasSearch = '';
  state.atlasEdgeType = '';
  state.atlasEpistemic = '';
  state.lastContract = null;
  state.lastPlanRes = null;
  state.s2LiveResult = null;
  state.requestSeq += 1;
  const graphsRes = await fetch('/api/graphs').then(r => r.json());
  state.graphs = graphsRes.graphs || [];
}
