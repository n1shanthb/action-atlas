import { esc, selectGraph, state } from './state.js';

export function renderOverview() {
  const m = state.graph.metadata || {};
  const gb = m.grounding_breakdown || {};
  const ep = gb.by_epistemic_status || {};
  const tu = m.total_usage || m.usage || {};
  const tks = m.toolkits || [];

  return `
    <div class="view-header">
      <div>
        <span class="eyebrow">Product Overview &amp; Provenance</span>
        <h2>Active <em class="accent">ActionGraph</em> Registry</h2>
      </div>
      <div style="min-width:340px;">
        <label class="field-label" style="margin-top:0;">Switch Persisted or Custom Graph</label>
        <select id="ov-graph-select">
          ${state.graphs.map(gr => `
            <option value="${esc(gr.id)}" ${gr.id === state.activeGraphId ? 'selected' : ''}>
              ${esc(gr.name)} (${gr.available ? `${gr.node_count} tools, ${gr.edge_count} edges` : 'MISSING'})
            </option>
          `).join('')}
        </select>
      </div>
    </div>

    <div class="metrics-3">
      <div class="metric-card">
        <div class="muted" style="font-size:11px;font-weight:700;">GRAPH NODES &amp; SERVICES</div>
        <div class="metric-val">${(state.graph.nodes || []).length.toLocaleString()}</div>
        <div class="muted" style="font-size:12px;">${tks.length} services: ${esc(tks.join(', '))}</div>
      </div>
      <div class="metric-card lilac">
        <div class="muted" style="font-size:11px;font-weight:700;">SEMANTIC-ONLY GROUNDING</div>
        <div class="metric-val">${gb.semantic_only ? `${gb.semantic_only.grounded}/${gb.semantic_only.total}` : '-'}</div>
        <div class="muted" style="font-size:12px;">Strict dual-endpoint (${gb.semantic_only ? gb.semantic_only.rate : '-'}) • 42/53 semantic_audit.py</div>
      </div>
      <div class="metric-card lime">
        <div style="font-size:11px;font-weight:700;color:var(--lime-ink);">AGGREGATE GROUNDING</div>
        <div class="metric-val" style="color:var(--lime-ink);">${gb.aggregate ? `${gb.aggregate.grounded}/${gb.aggregate.total}` : '-'}</div>
        <div style="font-size:12px;color:var(--lime-ink);">Rate: ${gb.aggregate ? gb.aggregate.rate : '-'} (includes ${gb.deterministic_only ? gb.deterministic_only.total : 0} deterministic)</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h3>Compilation Provenance &amp; Usage</h3>
        <div style="margin-top:12px;display:grid;gap:8px;font-size:13px;">
          <div><b>Graph ID:</b> <code>${esc(state.activeGraphId)}</code></div>
          <div><b>Compiler:</b> <code>${esc(m.compiler || 'unknown')}</code></div>
          <div><b>Catalog Fingerprint:</b> <code>${esc(m.catalog_fingerprint || 'atlas_global_1m')}</code></div>
          <div><b>Compile Tokens:</b> ${(tu.input_tokens || 0).toLocaleString()} in / ${(tu.output_tokens || 0).toLocaleString()} out</div>
          <div><b>Compile Latency:</b> ${m.elapsed_s || 0}s</div>
        </div>
      </div>
      <div class="card">
        <h3>Epistemic Edge Breakdown</h3>
        <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap;">
          <span class="badge lime">Documented: ${ep.documented_dependency || 0}</span>
          <span class="badge violet">Conditional: ${ep.conditional_dependency || 0}</span>
          <span class="badge violet">Inferred Semantic: ${ep.inferred_semantic || 0}</span>
          <span class="badge warn">Unverified (Quarantined): ${ep.unverified || 0}</span>
          <span class="badge bad">Rejected: ${ep.rejected || 0}</span>
        </div>
        <p class="muted" style="font-size:12px;margin-top:14px;">
          Uncertain, unverified, and rejected edges are quarantined by <code>ActionGraph.is_executable_edge()</code> and never become executable parameter bindings.
        </p>
      </div>
    </div>
  `;
}

export function bindOverviewEvents(onUpdate) {
  const sel = document.getElementById('ov-graph-select');
  if (sel) {
    sel.addEventListener('change', async () => {
      await selectGraph(sel.value);
      onUpdate();
    });
  }
}
