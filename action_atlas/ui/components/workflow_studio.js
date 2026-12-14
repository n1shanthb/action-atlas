import { esc, state } from './state.js';

const PRESETS = {
  s2: {
    goal: 'Create a Twilio queue and list members in that queue.',
    known: 'FriendlyName',
    org: 'AccountSid',
  },
  digest: {
    goal: 'List GitHub pull requests, list Jira projects, list Slack conversations, and list PagerDuty services.',
    known: 'owner,repo',
    org: 'cloud_id,Accept,Content-Type',
  },
  incident: {
    goal: 'List Stripe charges, inspect the target charge, refund it, notify Slack, create a Jira issue and PagerDuty incident, list GitHub pull requests, and send a Twilio SMS alert.',
    known: 'email,Text,charge,owner,repo,summary,To,incident',
    org: 'cloud_id,AccountSid,From,Accept,Content-Type,project_id',
  },
};

export function renderWorkflowStudio() {
  if (!state.studioGoal) {
    state.studioGoal = PRESETS.digest.goal;
    state.studioKnown = PRESETS.digest.known;
    state.studioOrg = PRESETS.digest.org;
    state.studioMode = 'offline';
    state.studioAuth = true;
    state.studioEquiv = true;
  }

  const c = state.lastContract;
  const res = state.lastPlanRes;
  const p = res?.plan;
  const s = res?.sandbox;
  const pm = res?.planning_meta || {};

  const statusBadge = !s ? '' : (
    s.overall_status === 'COMPLETED_OBJECTIVE' ? 'lime' :
    (s.overall_status === 'UNVERIFIED_OBJECTIVE' ? 'warn' : 'bad')
  );

  return `
    <div class="view-header">
      <div>
        <span class="eyebrow">Signature Experience #2 • Node-Based DAG &amp; Contract Sandbox</span>
        <h2>Workflow <em class="accent">Studio</em></h2>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button class="button secondary small" data-preset="s2">S2 Renamed-ID (QueueSid)</button>
        <button class="button secondary small" data-preset="digest">4-Service Digest</button>
        <button class="button secondary small" data-preset="incident">6-Service Incident &amp; Refund</button>
      </div>
    </div>

    <div class="studio-grid">
      <div style="display:flex;flex-direction:column;gap:14px;">
        <div class="card">
          <h3>1. Objective &amp; Planning Mode</h3>
          <label class="field-label">Natural-Language Objective</label>
          <textarea id="st-goal" rows="3">${esc(state.studioGoal)}</textarea>
          <label class="field-label">Planning Mode</label>
          <select id="st-mode">
            <option value="offline" ${state.studioMode === 'offline' ? 'selected' : ''}>Offline Graph Planning (0 tokens)</option>
            <option value="savant" ${state.studioMode === 'savant' ? 'selected' : ''}>Savant-Assisted Graph Planning (Live)</option>
          </select>
          <label class="field-label">Known User Inputs (comma-separated)</label>
          <input id="st-known" value="${esc(state.studioKnown)}" />
          <label class="field-label">Org Config Keys (comma-separated)</label>
          <input id="st-org" value="${esc(state.studioOrg)}" />
          <div style="margin-top:10px;display:grid;gap:6px;font-size:12px;">
            <label style="display:flex;align-items:center;gap:8px;"><input type="checkbox" id="st-auth" style="width:auto;" ${state.studioAuth ? 'checked' : ''} /> Simulated Authorization (refund, notification, mutation)</label>
            <label style="display:flex;align-items:center;gap:8px;"><input type="checkbox" id="st-equiv" style="width:auto;" ${state.studioEquiv ? 'checked' : ''} /> Evaluate with Equivalence Registry v1</label>
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:14px;">
            <button id="st-interpret" class="button secondary">1. Interpret Contract</button>
            <button id="st-run-raw" class="button primary">Run (Unconfirmed)</button>
          </div>
        </div>

        ${c ? `
          <div class="card lilac">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <h3>2. Confirm Objective Contract</h3>
              <span class="badge violet">user_confirmed_intent (&ne; benchmark GT)</span>
            </div>
            <div class="muted" style="font-size:12px;margin-bottom:8px;">
              <b>Missing Services:</b> ${esc((c.missing_services || []).join(', ') || 'None')}<br/>
              <b>Conditional:</b> ${esc((c.conditional_requirements || []).join('; ') || 'None')}<br/>
              <b>Authorizations:</b> ${esc((c.authorization_requirements || []).join(', ') || 'None')}
            </div>
            <label class="field-label">Required Services</label>
            <input id="st-c-svcs" value="${esc((c.required_services || []).join(', '))}" />
            <label class="field-label">Intended Milestones (Editable JSON)</label>
            <textarea id="st-c-ms" rows="4" style="font-family:var(--font-mono);font-size:11px;">${esc(JSON.stringify(c.proposed_milestones || {}, null, 2))}</textarea>
            <button id="st-confirm-run" class="button primary" style="width:100%;margin-top:10px;">Confirm Contract &amp; Simulate &rarr;</button>
          </div>
        ` : ''}
      </div>

      <div style="display:flex;flex-direction:column;gap:16px;">
        <div class="dag-canvas">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:8px;">
            <h3>Execution DAG &amp; Typed Parameter Ports</h3>
            ${s ? `<span class="badge ${statusBadge}">${esc(s.overall_status)} (${s.steps_successfully_simulated}/${s.steps_total} simulated ok)</span>` : '<span class="badge white">Ready to Plan</span>'}
          </div>
          ${res?.error ? `<div class="card" style="background:var(--bad-bg);color:var(--bad-ink);">${esc(res.error)}</div>` : ''}
          ${s ? `
            <div class="dag-row">
              ${s.trace.map((t, idx) => `
                ${idx > 0 ? '<div class="dag-arrow">&rarr;</div>' : ''}
                <div class="dag-node ${t.status === 'BLOCKED' ? 'blocked' : ''}">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">
                    <span class="badge white">${esc(t.toolkit || '-')}</span>
                    <span class="badge ${t.status === 'OK_SANDBOX' ? 'lime' : 'bad'}">${esc(t.status)}</span>
                  </div>
                  <div style="margin:8px 0 6px;font-weight:700;"><code>${esc(t.tool_id)}</code></div>
                  <div>
                    ${(t.bindings || []).map(b => `<span class="port-pill ${b.resolved ? 'ok' : 'bad'}">${esc(b.parameter)}: ${esc(b.classification)}</span>`).join('') || '<span class="muted" style="font-size:11px;">No required inputs</span>'}
                  </div>
                  ${t.reason ? `<div style="color:var(--bad-ink);font-size:11px;margin-top:6px;">${esc(t.reason)}</div>` : ''}
                </div>
              `).join('')}
            </div>
          ` : '<p class="muted" style="font-size:13px;">Interpret an objective contract or run planning on the left to inspect the node-based execution DAG.</p>'}
        </div>

        ${s ? `
          <div class="grid-2">
            <div class="card">
              <h3>Simulation &amp; Execution Trace</h3>
              <div style="margin-top:8px;font-size:12.5px;display:grid;gap:6px;">
                <div class="badge white">${esc(s.simulation_notice)}</div>
                <div><b>Assessment:</b> ${esc(s.objective_completion_assessment)}</div>
                <div><b>Step Counts:</b> ${s.steps_visited} visited • ${s.steps_attempted} attempted • ${s.steps_blocked} blocked • <b>${s.steps_successfully_simulated}</b> simulated ok</div>
                <div><b>Mode &amp; Usage:</b> ${esc(pm.mode)} (${esc(pm.model)}) • ${pm.usage?.input_tokens || 0} in / ${pm.usage?.output_tokens || 0} out • ${pm.elapsed_s || 0}s</div>
                <div><b>Graph Reuse:</b> ${p.reused_semantic_edges.length} semantic + ${p.reused_deterministic_edges.length} deterministic • ${p.prerequisites_added.length} prereqs added</div>
                <div><b>Provenance:</b> <span class="badge violet">${esc(res.contract_provenance)}</span></div>
              </div>
            </div>
            <div class="card">
              <h3>Parameter Binding Inspector</h3>
              <table style="margin-top:8px;">
                <thead><tr><th>Step Tool</th><th>Parameter</th><th>Classification</th><th>Source</th></tr></thead>
                <tbody>
                  ${s.trace.flatMap(t => (t.bindings || []).map(b => `
                    <tr>
                      <td><code>${esc(t.tool_id)}</code></td>
                      <td><code>${esc(b.parameter)}</code></td>
                      <td><span class="badge ${b.resolved ? 'lime' : 'bad'}">${esc(b.classification)}</span></td>
                      <td><code>${esc(b.source)}</code></td>
                    </tr>
                  `)).join('') || '<tr><td colspan="4" class="muted">No required bindings in plan.</td></tr>'}
                </tbody>
              </table>
            </div>
          </div>
        ` : ''}
      </div>
    </div>
  `;
}

export function bindWorkflowEvents(onUpdate) {
  const syncInputs = () => {
    state.studioGoal = document.getElementById('st-goal')?.value || '';
    state.studioMode = document.getElementById('st-mode')?.value || 'offline';
    state.studioKnown = document.getElementById('st-known')?.value || '';
    state.studioOrg = document.getElementById('st-org')?.value || '';
    state.studioAuth = !!document.getElementById('st-auth')?.checked;
    state.studioEquiv = !!document.getElementById('st-equiv')?.checked;
  };

  document.querySelectorAll('[data-preset]').forEach(btn => {
    btn.addEventListener('click', () => {
      const p = PRESETS[btn.getAttribute('data-preset')];
      state.studioGoal = p.goal;
      state.studioKnown = p.known;
      state.studioOrg = p.org;
      state.lastContract = null;
      state.lastPlanRes = null;
      onUpdate();
    });
  });

  const buildMaps = () => {
    const known = {}, org = {};
    state.studioKnown.split(',').map(s => s.trim()).filter(Boolean).forEach(k => known[k] = 'provided');
    state.studioOrg.split(',').map(s => s.trim()).filter(Boolean).forEach(k => org[k] = 'configured');
    const auths = { refund_approval: state.studioAuth, customer_notification_approval: state.studioAuth, mutation_approval: state.studioAuth };
    return { known, org, auths };
  };

  document.getElementById('st-interpret')?.addEventListener('click', async () => {
    syncInputs();
    const { known, org, auths } = buildMaps();
    const resp = await fetch('/api/contract', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ goal: state.studioGoal, known_inputs: known, org_config: org, authorizations: auths }),
    });
    const data = await resp.json();
    state.lastContract = data.contract;
    onUpdate();
  });

  const executePlan = async (useConfirmed) => {
    syncInputs();
    const { known, org, auths } = buildMaps();
    let reqSvcs = null, expMs = null, expPre = null, prov = 'unconfirmed';
    if (useConfirmed) {
      reqSvcs = (document.getElementById('st-c-svcs')?.value || '').split(',').map(s => s.trim().toLowerCase()).filter(Boolean);
      expMs = JSON.parse(document.getElementById('st-c-ms')?.value || '{}');
      expPre = [];
      prov = 'user_confirmed_intent';
    }
    const resp = await fetch('/api/plan', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        goal: state.studioGoal, mode: state.studioMode, api_key: state.apiKey || undefined,
        known_inputs: known, org_config: org, authorizations: auths, use_equivalence: state.studioEquiv,
        required_services: reqSvcs, expected_milestones: expMs, expected_prereqs: expPre, contract_provenance: prov,
      }),
    });
    state.lastPlanRes = await resp.json();
    onUpdate();
  };

  document.getElementById('st-run-raw')?.addEventListener('click', () => executePlan(false));
  document.getElementById('st-confirm-run')?.addEventListener('click', () => executePlan(true));
}
