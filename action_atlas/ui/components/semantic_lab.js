import { esc, state } from './state.js';

export function renderSemanticLab() {
  const ab = (state.benchmarks?.causal_ablation_5_arms || []).filter(r => r.objective_id === 'S2_twilio_renamed_queue');
  const s2 = state.s2LiveResult;

  return `
    <div class="view-header">
      <div>
        <span class="eyebrow">Signature Experience #3 • Interactive 3-State Causal Comparison</span>
        <h2>Semantic Dependency <em class="accent">Laboratory</em></h2>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button id="sem-run-enabled" class="button primary small">1. Run S2 (Enabled, bonus=0)</button>
        <button id="sem-run-removed" class="button secondary small">2. Remove :sid &rarr; QueueSid &amp; Rerun</button>
        <button id="sem-run-restored" class="button secondary small">3. Restore Edge &amp; Rerun</button>
      </div>
    </div>

    ${s2 ? `
      <div class="card ${s2.sandbox.overall_status === 'COMPLETED_OBJECTIVE' ? 'lime' : ''}" style="margin-bottom:18px;">
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
          <h3>Live Local Recomputation (${esc(s2.label)})</h3>
          <span class="badge ${s2.sandbox.overall_status === 'COMPLETED_OBJECTIVE' ? 'lime' : 'bad'}">${esc(s2.sandbox.overall_status)} (${s2.sandbox.steps_successfully_simulated}/${s2.sandbox.steps_total} simulated ok)</span>
        </div>
        <div style="margin-top:8px;font-size:13px;">
          <b>Mode:</b> <code>ranking_bonus=0.0</code>, non-mutating in-memory graph view •
          <b>Reused Semantic Edges:</b> ${s2.plan.reused_semantic_edges.length} •
          <b>Missing Inputs:</b> ${s2.sandbox.missing_required_params_count} •
          <b>Steps:</b> <code>${esc(s2.plan.ordered_steps.join(' -> '))}</code>
        </div>
        <div class="table-wrap" style="margin-top:10px;">
          <table>
            <thead><tr><th>Step Tool</th><th>Parameter</th><th>Classification</th><th>Source</th><th>Result</th></tr></thead>
            <tbody>
              ${s2.sandbox.trace.flatMap(t => (t.bindings || []).map(b => `
                <tr>
                  <td><code>${esc(t.tool_id)}</code></td>
                  <td><code>${esc(b.parameter)}</code></td>
                  <td><code>${esc(b.classification)}</code></td>
                  <td><code>${esc(b.source)}</code></td>
                  <td><span class="badge ${b.resolved ? 'lime' : 'bad'}">${b.resolved ? 'RESOLVED' : 'UNRESOLVED'}</span></td>
                </tr>
              `)).join('')}
            </tbody>
          </table>
        </div>
      </div>
    ` : ''}

    <div class="grid-2" style="margin-bottom:18px;">
      <div class="card">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <h3>Deterministic Graph Only (Arms A, B, D)</h3>
          <span class="badge bad">BLOCKED_PLAN (1/2 simulated)</span>
        </div>
        <p class="muted" style="font-size:13px;margin:10px 0;">
          <code>TWILIO_CREATEQUEUE</code> outputs <code>sid</code>, whereas <code>TWILIO_LISTMEMBER</code> requires <code>QueueSid</code>.
          Because <code>sid != QueueSid</code>, both <code>compile_deterministic</code> (4,413 edges) and <code>compile_deterministic_v2</code> (33,540 nested edges) fail to connect them.
        </p>
        <div class="dag-row">
          <div class="dag-node"><span class="badge lime">OK_SANDBOX</span><div style="margin-top:6px;"><code>TWILIO_CREATEQUEUE</code></div><span class="port-pill ok">out: sid</span></div>
          <div class="dag-arrow" style="color:var(--bad-ink);">&times;</div>
          <div class="dag-node blocked"><span class="badge bad">BLOCKED</span><div style="margin-top:6px;"><code>TWILIO_LISTMEMBER</code></div><span class="port-pill bad">QueueSid: missing_input</span></div>
        </div>
      </div>

      <div class="card lilac">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <h3>Savant-Enriched Global Graph (Arms C &amp; E)</h3>
          <span class="badge lime">COMPLETED_OBJECTIVE (2/2 simulated)</span>
        </div>
        <p class="muted" style="font-size:13px;margin:10px 0;">
          Savant's global compilation discovered <code>TWILIO_CREATEQUEUE &rarr; TWILIO_LISTMEMBER</code> (<code>:sid &rarr; QueueSid</code>, <code>passthrough</code>).
          Arm E (<code>ranking_bonus=0.0</code>) selects the exact same 2 tools and passes — proving semantic relationship utility (though not that 1.19M tokens were strictly required for this single edge).
        </p>
        <div class="dag-row">
          <div class="dag-node" style="background:var(--surface);"><span class="badge lime">OK_SANDBOX</span><div style="margin-top:6px;"><code>TWILIO_CREATEQUEUE</code></div><span class="port-pill ok">FriendlyName: user_literal</span></div>
          <div class="dag-arrow">&rarr;</div>
          <div class="dag-node" style="background:var(--surface);"><span class="badge lime">OK_SANDBOX</span><div style="margin-top:6px;"><code>TWILIO_LISTMEMBER</code></div><span class="port-pill ok">QueueSid: previous_step_output</span></div>
        </div>
      </div>
    </div>

    <div class="card">
      <h3>Recorded 5-Arm S2 Benchmark Results (<code>S2_twilio_renamed_queue</code>)</h3>
      <div class="table-wrap" style="margin-top:10px;">
        <table>
          <thead><tr><th>Arm</th><th>Status</th><th>Milestones</th><th>Prereqs</th><th>Simulated OK</th><th>Missing</th><th>Semantic Edges</th><th>Latency (ms)</th></tr></thead>
          <tbody>
            ${ab.map(r => `
              <tr>
                <td><code>${esc(r.arm)}</code></td>
                <td><span class="badge ${r.overall_status === 'COMPLETED_OBJECTIVE' ? 'lime' : 'bad'}">${esc(r.overall_status)}</span></td>
                <td>${esc(r.milestones)}</td><td>${esc(r.prereqs)}</td><td>${esc(r.simulated_ok)}</td>
                <td>${r.missing_inputs}</td><td>${r.semantic_edges_used}</td><td>${r.latency_ms}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

export function bindSemanticLabEvents(onUpdate) {
  const runS2 = async (label, excludeEdges) => {
    const resp = await fetch('/api/plan', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        goal: 'Create a Twilio queue and list members in that queue.',
        mode: 'offline',
        ranking_bonus: 0.0,
        exclude_edges: excludeEdges,
        known_inputs: { FriendlyName: 'support-q' },
        org_config: { AccountSid: 'AC123' },
        expected_milestones: { create: ['TWILIO_CREATEQUEUE'], members: ['TWILIO_LISTMEMBER'] },
        expected_prereqs: [[['TWILIO_CREATEQUEUE'], ['TWILIO_LISTMEMBER']]],
        contract_provenance: 'benchmark_ground_truth',
      }),
    });
    const data = await resp.json();
    state.s2LiveResult = { ...data, label };
    onUpdate();
  };

  document.getElementById('sem-run-enabled')?.addEventListener('click', () => runS2('1. Relationship Enabled', []));
  document.getElementById('sem-run-removed')?.addEventListener('click', () => runS2('2. Relationship Removed', [{ from: 'TWILIO_CREATEQUEUE', to: 'TWILIO_LISTMEMBER' }]));
  document.getElementById('sem-run-restored')?.addEventListener('click', () => runS2('3. Relationship Restored', []));
}
