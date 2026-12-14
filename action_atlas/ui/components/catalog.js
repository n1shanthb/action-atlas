import { esc, state } from './state.js';

export function renderCatalog() {
  const nodes = state.graph.nodes || [];
  const tks = [...new Set(nodes.map(n => n.toolkit))].sort();
  const q = (state.catSearch || '').trim().toLowerCase();
  const ftk = state.catTk || '';
  const rows = nodes.filter(n => (!ftk || n.toolkit === ftk) && (!q || n.id.toLowerCase().includes(q) || (n.description || '').toLowerCase().includes(q) || (n.path || '').toLowerCase().includes(q)));
  const selected = nodes.find(n => n.id === state.selectedToolId) || rows[0];

  return `
    <div class="view-header">
      <div>
        <span class="eyebrow">Normalized API &amp; MCP Specifications</span>
        <h2>Tool <em class="accent">Catalog</em></h2>
      </div>
      <span class="badge violet">${rows.length} / ${nodes.length} tools</span>
    </div>

    <div class="card" style="margin-bottom:16px;display:flex;gap:12px;flex-wrap:wrap;align-items:center;">
      <input id="cat-q" style="max-width:340px;" value="${esc(state.catSearch || '')}" placeholder="Search tool ID, path, or description..." />
      <select id="cat-tk" style="max-width:220px;">
        <option value="">All Toolkits (${tks.length})</option>
        ${tks.map(t => `<option value="${esc(t)}" ${ftk === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}
      </select>
    </div>

    <div class="grid-2" style="grid-template-columns:1.35fr 1fr;align-items:start;">
      <div class="card" style="padding:0;overflow:hidden;">
        <table>
          <thead><tr><th>Tool ID</th><th>Toolkit</th><th>Method</th><th>Path</th><th>Required Inputs</th></tr></thead>
          <tbody>
            ${rows.slice(0, 120).map(n => `
              <tr class="clickable" data-tool="${esc(n.id)}">
                <td><code>${esc(n.id)}</code></td>
                <td>${esc(n.toolkit)}</td>
                <td><span class="badge white">${esc(n.method || 'ACTION')}</span></td>
                <td><code>${esc(n.path || '-')}</code></td>
                <td>${esc(((n.input_schema || {}).required || []).join(', ') || '-')}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
      <div class="card">
        <h3>${selected ? esc(selected.id) : 'Schema Inspector'}</h3>
        <p class="muted" style="font-size:12px;">${selected ? esc(selected.description || '') : 'Select any tool row to inspect its normalized schema.'}</p>
        <pre style="max-height:520px;margin-top:10px;">${selected ? esc(JSON.stringify(selected, null, 2)) : '{}'}</pre>
      </div>
    </div>
  `;
}

export function bindCatalogEvents(onUpdate) {
  document.getElementById('cat-q')?.addEventListener('input', e => { state.catSearch = e.target.value; onUpdate(); });
  document.getElementById('cat-tk')?.addEventListener('change', e => { state.catTk = e.target.value; onUpdate(); });
  document.querySelectorAll('[data-tool]').forEach(tr => {
    tr.addEventListener('click', () => {
      state.selectedToolId = tr.getAttribute('data-tool');
      onUpdate();
    });
  });
}
