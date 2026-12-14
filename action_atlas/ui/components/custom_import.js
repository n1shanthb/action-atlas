import { esc, state } from './state.js';

export function renderCustomImport() {
  return `
    <div class="view-header">
      <div>
        <span class="eyebrow">Isolated Graph Compilation</span>
        <h2>Custom Catalog <em class="accent">Import</em></h2>
      </div>
      <span class="badge white">Never overwrites flagship atlas_global_1m</span>
    </div>

    <div class="grid-2">
      <div class="card">
        <h3>Compile Existing Benchmark Catalog</h3>
        <label class="field-label">Available Catalogs (v1 &amp; v2 incl. 2,376-tool full)</label>
        <select id="imp-cat-select">
          ${state.catalogs.map(c => `<option value="${esc(c.name)}">[${esc(c.suite)}] ${esc(c.name)} (${Math.round(c.bytes / 1024)} KB)</option>`).join('')}
        </select>
        <label class="field-label">Compilation Mode</label>
        <select id="imp-mode">
          <option value="deterministic">Deterministic (0 tokens)</option>
          <option value="hybrid">Hybrid (Deterministic + Savant)</option>
          <option value="savant">Savant Semantic</option>
        </select>
        <button id="imp-run-cat" class="button primary" style="margin-top:14px;width:100%;">Import &amp; Compile Catalog</button>
      </div>

      <div class="card">
        <h3>Paste or Upload Custom OpenAPI / MCP / Catalog JSON</h3>
        <input type="file" id="imp-file" accept=".json" style="margin-top:8px;" />
        <label class="field-label">Custom JSON Specification</label>
        <textarea id="imp-json" rows="7" placeholder='{"tools":[{"name":"list_orders","outputSchema":{"type":"object","properties":{"order_id":{"type":"string"}}}}]}'></textarea>
        <button id="imp-run-json" class="button primary" style="margin-top:12px;width:100%;">Compile Isolated Custom Graph</button>
        <div id="imp-status" style="margin-top:10px;"></div>
      </div>
    </div>
  `;
}

export function bindCustomImportEvents(onSuccess) {
  document.getElementById('imp-file')?.addEventListener('change', e => {
    const f = e.target.files[0];
    if (!f) return;
    const r = new FileReader();
    r.onload = () => { document.getElementById('imp-json').value = r.result; };
    r.readAsText(f);
  });

  const runIngest = async (body) => {
    const st = document.getElementById('imp-status');
    st.innerHTML = '<span class="badge violet">Compiling...</span>';
    const resp = await fetch('/api/ingest', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await resp.json();
    if (!resp.ok) {
      st.innerHTML = `<div class="badge bad" style="padding:10px;border-radius:12px;">${esc(data.error || 'Compilation failed')}</div>`;
      return;
    }
    state.graph = data;
    state.activeGraphId = data.metadata?.graph_id || 'custom';
    const graphsRes = await fetch('/api/graphs').then(r => r.json());
    state.graphs = graphsRes.graphs || [];
    onSuccess();
  };

  document.getElementById('imp-run-cat')?.addEventListener('click', () => {
    runIngest({
      catalog_name: document.getElementById('imp-cat-select').value,
      mode: document.getElementById('imp-mode').value,
      api_key: state.apiKey || undefined,
    });
  });

  document.getElementById('imp-run-json')?.addEventListener('click', () => {
    const st = document.getElementById('imp-status');
    let payload;
    try { payload = JSON.parse(document.getElementById('imp-json').value); }
    catch (err) { st.innerHTML = `<div class="badge bad">Malformed JSON: ${esc(err.message)}</div>`; return; }
    runIngest({
      payload,
      mode: document.getElementById('imp-mode').value,
      api_key: state.apiKey || undefined,
      graph_name: 'Custom Spec',
    });
  });
}
