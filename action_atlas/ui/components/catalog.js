import { esc, state } from './state.js';

const PAGE_SIZE = 50;

function stripHtml(html) {
  return String(html || '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
}

export function renderCatalog() {
  const nodes = state.graph.nodes || [];
  const tks = [...new Set(nodes.map(n => n.toolkit))].sort();
  const q = (state.catSearch || '').trim().toLowerCase();
  const ftk = state.catTk || '';
  const rows = nodes.filter(n =>
    (!ftk || n.toolkit === ftk) &&
    (!q || n.id.toLowerCase().includes(q) || stripHtml(n.description).toLowerCase().includes(q) || (n.path || '').toLowerCase().includes(q))
  );
  const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const page = Math.min(Math.max(0, state.catPage || 0), totalPages - 1);
  state.catPage = page;
  const pageRows = rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const selected = rows.find(n => n.id === state.selectedToolId) || pageRows[0] || null;

  return `
    <div class="view-header">
      <div>
        <span class="eyebrow">Normalized API &amp; MCP Specifications</span>
        <h2>Tool <em class="accent">Catalog</em></h2>
      </div>
      <span class="badge violet">${rows.length} / ${nodes.length} tools (Page ${page + 1}/${totalPages})</span>
    </div>

    <div class="card" style="margin-bottom:16px;display:flex;gap:12px;flex-wrap:wrap;align-items:center;justify-content:space-between;">
      <div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;flex:1;min-width:240px;">
        <input id="cat-q" style="max-width:340px;" value="${esc(state.catSearch || '')}" placeholder="Search tool ID, path, or description..." />
        <select id="cat-tk" style="max-width:220px;">
          <option value="">All Toolkits (${tks.length})</option>
          ${tks.map(t => `<option value="${esc(t)}" ${ftk === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}
        </select>
      </div>
      <div style="display:flex;gap:8px;align-items:center;">
        <button id="cat-prev" class="button secondary small" ${page === 0 ? 'disabled' : ''}>&larr; Prev</button>
        <span class="muted" style="font-size:12px;">${page * PAGE_SIZE + (pageRows.length ? 1 : 0)}–${page * PAGE_SIZE + pageRows.length} of ${rows.length}</span>
        <button id="cat-next" class="button secondary small" ${page >= totalPages - 1 ? 'disabled' : ''}>Next &rarr;</button>
      </div>
    </div>

    <div class="catalog-grid">
      <div class="card" style="padding:0;overflow:hidden;">
        <div class="table-wrap">
          <table>
            <thead><tr><th>Tool ID</th><th>Toolkit</th><th>Method</th><th>Path</th><th>Required Inputs</th></tr></thead>
            <tbody>
              ${pageRows.map(n => `
                <tr class="clickable" data-tool="${esc(n.id)}" style="${selected && selected.id === n.id ? 'background:var(--lilac-soft);' : ''}">
                  <td><code>${esc(n.id)}</code></td>
                  <td>${esc(n.toolkit)}</td>
                  <td><span class="badge white">${esc(n.method || 'ACTION')}</span></td>
                  <td><code>${esc(n.path || '-')}</code></td>
                  <td>${esc(((n.input_schema || {}).required || []).join(', ') || '-')}</td>
                </tr>
              `).join('') || '<tr><td colspan="5" class="muted">No tools match current filters.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
      <div class="card">
        <h3>${selected ? esc(selected.id) : 'Schema Inspector'}</h3>
        <p class="muted" style="font-size:12px;">${selected ? esc(stripHtml(selected.description)) : 'Select any tool row to inspect its normalized schema.'}</p>
        <pre style="max-height:520px;margin-top:10px;">${selected ? esc(JSON.stringify(selected, null, 2)) : '{}'}</pre>
      </div>
    </div>
  `;
}

export function bindCatalogEvents(onUpdate) {
  const qEl = document.getElementById('cat-q');
  qEl?.addEventListener('input', e => {
    const pos = e.target.selectionStart;
    state.catSearch = e.target.value;
    state.catPage = 0;
    onUpdate();
    const nextEl = document.getElementById('cat-q');
    if (nextEl) { nextEl.focus(); nextEl.setSelectionRange(pos, pos); }
  });
  document.getElementById('cat-tk')?.addEventListener('change', e => {
    state.catTk = e.target.value;
    state.catPage = 0;
    onUpdate();
  });
  document.getElementById('cat-prev')?.addEventListener('click', () => {
    if (state.catPage > 0) { state.catPage -= 1; onUpdate(); }
  });
  document.getElementById('cat-next')?.addEventListener('click', () => {
    state.catPage += 1;
    onUpdate();
  });
  document.querySelectorAll('[data-tool]').forEach(tr => {
    tr.addEventListener('click', () => {
      state.selectedToolId = tr.getAttribute('data-tool');
      onUpdate();
    });
  });
}
