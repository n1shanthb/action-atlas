import { esc, state } from './state.js';

export function renderAtlasExplorer() {
  const nodes = state.graph.nodes || [];
  const edges = state.graph.edges || [];
  const toolkits = [...new Set(nodes.map(n => n.toolkit))].sort();
  const edgeTypes = [...new Set(edges.map(e => e.type))].sort();

  const fTk = state.selectedCluster;
  const fEp = state.atlasEpistemic || '';
  const fType = state.atlasEdgeType || '';
  const q = (state.atlasSearch || '').trim().toLowerCase();
  const nodeMap = Object.fromEntries(nodes.map(n => [n.id, n]));

  let filteredEdges = edges.filter(e => (!fType || e.type === fType) && (!fEp || e.epistemic_status === fEp));
  if (fTk) filteredEdges = filteredEdges.filter(e => nodeMap[e.from]?.toolkit === fTk || nodeMap[e.to]?.toolkit === fTk);
  if (q) filteredEdges = filteredEdges.filter(e => e.from.toLowerCase().includes(q) || e.to.toLowerCase().includes(q));
  if (state.selectedNodeId) filteredEdges = filteredEdges.filter(e => e.from === state.selectedNodeId || e.to === state.selectedNodeId);

  const clusterCards = toolkits.map(tk => {
    const tkNodes = nodes.filter(n => n.toolkit === tk);
    const tkEdges = edges.filter(e => nodeMap[e.from]?.toolkit === tk || nodeMap[e.to]?.toolkit === tk);
    const savEdges = tkEdges.filter(e => e.source_mechanism !== 'deterministic_schema').length;
    return `
      <div class="cluster-card ${fTk === tk ? 'active' : ''}" data-cluster="${esc(tk)}">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <b style="font-family:var(--font-display);font-size:15px;text-transform:capitalize;">${esc(tk)}</b>
          <span class="badge ${savEdges ? 'violet' : 'white'}">${savEdges} Savant</span>
        </div>
        <div class="muted" style="font-size:12px;margin-top:6px;">${tkNodes.length} tools • ${tkEdges.length} edges</div>
      </div>
    `;
  }).join('');

  // Focused neighborhood nodes (top 14 connected nodes from filteredEdges)
  const focusMap = new Map();
  for (const e of filteredEdges.slice(0, 24)) {
    if (!focusMap.has(e.from)) focusMap.set(e.from, nodeMap[e.from]);
    if (!focusMap.has(e.to)) focusMap.set(e.to, nodeMap[e.to]);
    if (focusMap.size >= 14) break;
  }
  const focusNodes = [...focusMap.values()].filter(Boolean);

  return `
    <div class="view-header">
      <div>
        <span class="eyebrow">Signature Experience #1 • Non-Hairball Cluster Explorer</span>
        <h2>Global <em class="accent">Action Atlas</em></h2>
      </div>
      <span class="badge violet">Showing ${focusNodes.length} focused nodes (${nodes.length} total) • ${filteredEdges.length} matching edges</span>
    </div>

    <div class="atlas-grid">
      <div class="card">
        <h3>Filters &amp; Search</h3>
        <label class="field-label">Search Tool ID</label>
        <input id="atlas-search" value="${esc(state.atlasSearch || '')}" placeholder="e.g. TWILIO_CREATEQUEUE" />
        <label class="field-label">Edge Type</label>
        <select id="atlas-type">
          <option value="">All Edge Types</option>
          ${edgeTypes.map(t => `<option value="${esc(t)}" ${fType === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}
        </select>
        <label class="field-label">Epistemic Status</label>
        <select id="atlas-ep">
          <option value="">All Epistemic</option>
          ${['documented_dependency', 'conditional_dependency', 'inferred_semantic', 'unverified'].map(ep => `<option value="${ep}" ${fEp === ep ? 'selected' : ''}>${ep}</option>`).join('')}
        </select>
        <button id="atlas-reset" class="button secondary small" style="margin-top:12px;width:100%;">Clear Focus &amp; Filters</button>
      </div>

      <div style="display:flex;flex-direction:column;gap:14px;">
        <div class="card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <h3>Service Ecosystem Clusters (Click to Focus)</h3>
            ${fTk ? `<span class="badge violet">Focused: ${esc(fTk)}</span>` : '<span class="muted" style="font-size:12px;">All 6 ecosystems</span>'}
          </div>
          <div class="cluster-grid">${clusterCards}</div>
        </div>

        <div class="card">
          <h3>Focused Dependency Neighborhood</h3>
          <p class="muted" style="font-size:12px;margin:4px 0 12px;">Click any tool node below to inspect its direct upstream/downstream semantic &amp; deterministic links.</p>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;">
            ${focusNodes.map(n => `
              <button class="button small ${state.selectedNodeId === n.id ? 'primary' : 'secondary'}" data-node="${esc(n.id)}">
                <code>${esc(n.id)}</code>
              </button>
            `).join('') || '<span class="muted">No connected tools match current filters.</span>'}
          </div>
          <div style="display:grid;gap:8px;">
            ${filteredEdges.slice(0, 12).map(e => `
              <div style="padding:10px 12px;border:1px solid var(--border);border-radius:14px;background:${e.source_mechanism !== 'deterministic_schema' ? 'var(--lilac-soft)' : 'var(--canvas)'};">
                <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;">
                  <span><code>${esc(e.from)}</code> &rarr; <code>${esc(e.to)}</code></span>
                  <span>
                    <span class="badge ${e.source_mechanism !== 'deterministic_schema' ? 'violet' : 'white'}">${esc(e.source_mechanism)}</span>
                    <span class="badge ${e.epistemic_status === 'unverified' ? 'warn' : 'lime'}">${esc(e.epistemic_status)}</span>
                  </span>
                </div>
                <div class="muted" style="font-size:11.5px;margin-top:4px;">
                  ${esc(e.type)} • field: <code>${esc(e.field || '-')}</code> ${e.transformation ? `• transform: <code>${esc(e.transformation)}</code>` : ''}
                </div>
              </div>
            `).join('')}
          </div>
        </div>
      </div>

      <div class="card">
        <h3>Semantic Relationship Inspector</h3>
        <div style="margin-top:10px;display:grid;gap:10px;max-height:560px;overflow:auto;">
          ${filteredEdges.slice(0, 25).map(e => `
            <div style="padding-bottom:10px;border-bottom:1px solid var(--border);font-size:12px;">
              <div><b>${esc(e.from)}</b> &rarr; <b>${esc(e.to)}</b></div>
              <div class="muted" style="margin:3px 0;">field: <code>${esc(e.field || '-')}</code> | ${esc(e.certainty)}</div>
              <pre>${esc(e.evidence || 'No documentation evidence cited')}</pre>
            </div>
          `).join('') || '<div class="muted">No edges match filters.</div>'}
        </div>
      </div>
    </div>
  `;
}

export function bindAtlasEvents(onUpdate) {
  document.getElementById('atlas-search')?.addEventListener('input', e => {
    const pos = e.target.selectionStart;
    state.atlasSearch = e.target.value;
    onUpdate();
    const nextEl = document.getElementById('atlas-search');
    if (nextEl) { nextEl.focus(); nextEl.setSelectionRange(pos, pos); }
  });
  document.getElementById('atlas-type')?.addEventListener('change', e => { state.atlasEdgeType = e.target.value; onUpdate(); });
  document.getElementById('atlas-ep')?.addEventListener('change', e => { state.atlasEpistemic = e.target.value; onUpdate(); });
  document.getElementById('atlas-reset')?.addEventListener('click', () => {
    state.selectedCluster = ''; state.selectedNodeId = null; state.atlasSearch = ''; state.atlasEdgeType = ''; state.atlasEpistemic = '';
    onUpdate();
  });
  document.querySelectorAll('[data-cluster]').forEach(el => {
    el.addEventListener('click', () => {
      const c = el.getAttribute('data-cluster');
      state.selectedCluster = state.selectedCluster === c ? '' : c;
      state.selectedNodeId = null;
      onUpdate();
    });
  });
  document.querySelectorAll('[data-node]').forEach(el => {
    el.addEventListener('click', () => {
      const nid = el.getAttribute('data-node');
      state.selectedNodeId = state.selectedNodeId === nid ? null : nid;
      onUpdate();
    });
  });
}
