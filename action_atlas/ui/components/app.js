import { esc, loadInitialData, state } from './state.js';
import { renderLanding } from './landing.js';
import { bindOverviewEvents, renderOverview } from './overview.js';
import { bindAtlasEvents, renderAtlasExplorer } from './atlas_explorer.js';
import { bindCatalogEvents, renderCatalog } from './catalog.js';
import { bindWorkflowEvents, renderWorkflowStudio } from './workflow_studio.js';
import { bindSemanticLabEvents, renderSemanticLab } from './semantic_lab.js';
import { bindBenchmarkEvents, renderBenchmarkLab } from './benchmark_lab.js';
import { bindCustomImportEvents, renderCustomImport } from './custom_import.js';
import { bindSettingsEvents, renderSettingsModal } from './settings_modal.js';

const TABS = [
  ['landing', 'Landing'],
  ['overview', 'Overview'],
  ['atlas', 'Global Atlas'],
  ['catalog', 'Catalog'],
  ['studio', 'Workflow Studio'],
  ['semantic', 'Semantic Lab'],
  ['benchmark', 'Benchmark Lab'],
  ['import', 'Custom Import'],
];
const VALID_VIEWS = new Set(TABS.map(([id]) => id));

function viewFromHash() {
  const h = (window.location.hash || '').replace(/^#\/?/, '').trim();
  return VALID_VIEWS.has(h) ? h : 'landing';
}

function navigate(view) {
  const target = VALID_VIEWS.has(view) ? view : 'landing';
  state.view = target;
  if (window.location.hash !== `#${target}`) {
    window.location.hash = `#${target}`;
  }
  render();
}

window.addEventListener('hashchange', () => {
  const next = viewFromHash();
  if (state.view !== next) {
    state.view = next;
    render();
  }
});

function render() {
  const nCount = (state.graph.nodes || []).length;
  const eCount = (state.graph.edges || []).length;

  let bodyHtml = '';
  if (state.view === 'landing') bodyHtml = renderLanding(navigate);
  else if (state.view === 'overview') bodyHtml = renderOverview();
  else if (state.view === 'atlas') bodyHtml = renderAtlasExplorer();
  else if (state.view === 'catalog') bodyHtml = renderCatalog();
  else if (state.view === 'studio') bodyHtml = renderWorkflowStudio();
  else if (state.view === 'semantic') bodyHtml = renderSemanticLab();
  else if (state.view === 'benchmark') bodyHtml = renderBenchmarkLab();
  else if (state.view === 'import') bodyHtml = renderCustomImport();

  document.getElementById('app').innerHTML = `
    <div class="shell">
      <header class="header">
        <a class="brand" data-nav="landing" href="#landing">
          <span class="brand-mark">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#dfffab" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="5" cy="12" r="2.5"/><circle cx="19" cy="6" r="2.5"/><circle cx="19" cy="18" r="2.5"/>
              <path d="M7.5 11L16.5 7M7.5 13L16.5 17"/>
            </svg>
          </span>
          Action Atlas
        </a>
        <nav class="nav">
          ${TABS.map(([id, label]) => `<button class="nav-btn ${state.view === id ? 'active' : ''}" data-nav="${id}">${label}</button>`).join('')}
        </nav>
        <div class="top-actions">
          <span class="badge violet" id="hdr-graph-pill">${esc(state.activeGraphId)} (${nCount} tools • ${eCount} edges)</span>
          <button class="button secondary small" id="open-settings">${state.apiKey ? 'API Key Set' : 'Settings'}</button>
        </div>
      </header>
      <main>${bodyHtml}</main>
    </div>
    ${renderSettingsModal()}
  `;

  document.querySelectorAll('[data-nav]').forEach(el => {
    el.addEventListener('click', e => {
      e.preventDefault();
      navigate(el.getAttribute('data-nav'));
    });
  });
  document.getElementById('open-settings')?.addEventListener('click', () => {
    state.settingsOpen = true;
    render();
  });

  if (state.view === 'overview') bindOverviewEvents(render);
  else if (state.view === 'atlas') bindAtlasEvents(render);
  else if (state.view === 'catalog') bindCatalogEvents(render);
  else if (state.view === 'studio') bindWorkflowEvents(render);
  else if (state.view === 'semantic') bindSemanticLabEvents(render);
  else if (state.view === 'benchmark') bindBenchmarkEvents(render);
  else if (state.view === 'import') bindCustomImportEvents(() => navigate('overview'));
  bindSettingsEvents(render);
}

state.view = viewFromHash();
loadInitialData().then(render);
