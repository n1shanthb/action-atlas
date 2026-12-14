import { esc, state } from './state.js';

export function renderSettingsModal() {
  if (!state.settingsOpen) return '';
  return `
    <div class="modal-backdrop" id="cfg-backdrop">
      <div class="modal-card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
          <h3>Settings &amp; API Configuration</h3>
          <button id="cfg-close" class="button secondary small">Close</button>
        </div>
        <p class="muted" style="font-size:12.5px;">
          Enter an optional <code>SUBQ_API_KEY</code> for live Savant-assisted planning and compilation.
          The key stays strictly in browser memory and is never persisted to disk, artifacts, or logs.
        </p>
        <label class="field-label">Transient SUBQ_API_KEY</label>
        <input id="cfg-key" type="password" value="${esc(state.apiKey)}" placeholder="Leave blank to use server .env or offline mode" autocomplete="off" />
        <div style="display:flex;gap:10px;margin-top:16px;justify-content:flex-end;">
          <button id="cfg-clear" class="button secondary small">Clear Key</button>
          <button id="cfg-save" class="button primary small">Save in Memory</button>
        </div>
      </div>
    </div>
  `;
}

export function bindSettingsEvents(onUpdate) {
  document.getElementById('cfg-close')?.addEventListener('click', () => { state.settingsOpen = false; onUpdate(); });
  document.getElementById('cfg-clear')?.addEventListener('click', () => { state.apiKey = ''; state.settingsOpen = false; onUpdate(); });
  document.getElementById('cfg-save')?.addEventListener('click', () => {
    state.apiKey = document.getElementById('cfg-key')?.value.trim() || '';
    state.settingsOpen = false;
    onUpdate();
  });
}
