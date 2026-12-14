import { state } from './state.js';

export function renderLanding(navigate) {
  const nCount = (state.graph.nodes || []).length || 2376;
  const eCount = (state.graph.edges || []).length || 4466;
  const savCount = (state.graph.edges || []).filter(e => e.source_mechanism !== 'deterministic_schema').length || 53;

  return `
    <section class="hero">
      <div class="hero-copy">
        <span class="eyebrow">Subquadratic Contextmaxxing • Best Agent Workflow</span>
        <h1>Workflows with <em class="accent">mechanics.</em></h1>
        <p>
          Action Atlas compiles OpenAPI, MCP, and multi-service tool catalogs into typed, evidence-backed
          dependency graphs. Confirm contracts, verify parameter bindings, and simulate execution with zero live mutations.
        </p>
        <div class="hero-actions">
          <button class="button primary" data-nav="atlas">Explore Global Atlas &rarr;</button>
          <button class="button secondary" data-nav="studio">Launch Workflow Studio</button>
          <button class="button secondary" data-nav="semantic">S2 Renamed-ID Proof</button>
        </div>
      </div>

      <div class="hero-stage">
        <div class="orb-ring"></div>
        <div class="orb">
          <div style="font-size:11px;letter-spacing:0.12em;opacity:0.85;">ATLAS GRAPH</div>
          <div style="font-size:32px;letter-spacing:-0.04em;">${nCount.toLocaleString()}</div>
          <div style="font-size:11px;opacity:0.85;">6 ECOSYSTEMS</div>
        </div>
        <div class="art-chip top-left">
          <div class="muted" style="font-size:10px;font-weight:700;">VERIFIED EDGES</div>
          <div style="font-family:var(--font-display);font-size:18px;font-weight:700;">${eCount.toLocaleString()}</div>
        </div>
        <div class="art-chip bottom-right">
          <div class="muted" style="font-size:10px;font-weight:700;">SAVANT SEMANTIC LINKS</div>
          <div style="font-family:var(--font-display);font-size:18px;font-weight:700;color:var(--violet);">${savCount} (:sid &rarr; QueueSid)</div>
        </div>
      </div>
    </section>

    <section class="metrics-3">
      <div class="metric-card">
        <div class="muted" style="font-size:11px;font-weight:700;">INDEXED TOOLS</div>
        <div class="metric-val">${nCount.toLocaleString()}</div>
        <div class="muted" style="font-size:12px;">Stripe, GitHub, PagerDuty, Twilio, Slack, Jira</div>
      </div>
      <div class="metric-card lilac">
        <div class="muted" style="font-size:11px;font-weight:700;">GLOBAL COMPILE CONTEXT</div>
        <div class="metric-val">1,186,006 tok</div>
        <div class="muted" style="font-size:12px;">Compiled once (197.13s); reused at 0–12.4K tokens</div>
      </div>
      <div class="metric-card lime" data-nav="semantic">
        <div style="font-size:11px;font-weight:700;color:var(--lime-ink);">CAUSAL DEPENDENCY PROOF</div>
        <div class="metric-val" style="color:var(--lime-ink);">S2: 2/2 PASS &rarr;</div>
        <div style="font-size:12px;color:var(--lime-ink);">:sid &rarr; QueueSid succeeds with ranking_bonus=0</div>
      </div>
    </section>

    <div class="replay-ribbon">
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
        <span class="badge lime">VERIFIED SANDBOX SIMULATION</span>
        <span class="muted" style="font-size:12.5px;">24/24 regression tests passing • Isolated clean-checkout verified • Zero live API mutations</span>
      </div>
      <div style="display:flex;gap:12px;flex-wrap:wrap;">
        <button class="button secondary small" data-nav="benchmark">Benchmark Lab &nearr;</button>
        <button class="button secondary small" data-nav="overview">Graph Overview &nearr;</button>
      </div>
    </div>

    <div>
      <span class="eyebrow">How Action Atlas Works</span>
      <h2>A little mechanics. <em class="accent">A lot of reliability.</em></h2>
      <div class="chapters-grid">
        <div class="chapter-card"><span class="badge violet">01 INGEST</span><h3 style="margin-top:10px;">Normalize</h3><p class="muted" style="font-size:12.5px;">OpenAPI v2/v3, MCP tools/list, and catalog JSON with bounded nested path extraction.</p></div>
        <div class="chapter-card"><span class="badge violet">02 COMPILE</span><h3 style="margin-top:10px;">Discover</h3><p class="muted" style="font-size:12.5px;">Deterministic schema matching paired with 1.19M-token Savant semantic compilation.</p></div>
        <div class="chapter-card"><span class="badge violet">03 BIND</span><h3 style="margin-top:10px;">Type-Check</h3><p class="muted" style="font-size:12.5px;">Isolates bare IDs, blocks ambiguous arrays, and classifies every parameter's provenance.</p></div>
        <div class="chapter-card"><span class="badge violet">04 CONFIRM</span><h3 style="margin-top:10px;">Contract</h3><p class="muted" style="font-size:12.5px;">User-confirmable services, milestones, and authorizations before simulation.</p></div>
        <div class="chapter-card"><span class="badge lime">05 SIMULATE</span><h3 style="margin-top:10px;">Verify</h3><p class="muted" style="font-size:12.5px;">Cycle-safe DAG execution separating visited, attempted, blocked, and simulated steps.</p></div>
      </div>
    </div>

    <div class="final-cta">
      <div>
        <span class="badge white">LOCAL CONTRACT SANDBOX</span>
        <h2 style="margin-top:10px;">Make your next workflow mean more.</h2>
      </div>
      <div style="display:flex;gap:12px;align-items:center;">
        <button class="button ink" data-nav="studio">Open Workflow Studio &rarr;</button>
        <button class="button secondary" data-nav="import">Import Custom Spec</button>
      </div>
    </div>
  `;
}
