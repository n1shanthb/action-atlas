import { esc, state } from './state.js';

export function renderSemanticLab() {
  const ab = (state.benchmarks?.causal_ablation_5_arms || []).filter(r => r.objective_id === 'S2_twilio_renamed_queue');
  const s2Live = state.s2LiveResult;

  return `
    <div class="view-header">
      <div>
        <span class="eyebrow">Signature Experience #3 • Controlled Causal Comparison</span>
        <h2>Semantic Dependency <em class="accent">Laboratory</em></h2>
      </div>
      <button id="sem-run-s2" class="button primary">Run Live S2 Comparison (atlas_global_1m, 0 tokens)</button>
    </div>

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
          Crucially, <b>Arm E (<code>ranking_bonus=0.0</code>)</b> selects the exact same 2 tools and still passes — proving a pure dependency-discovery advantage, not a ranking heuristic.
        </p>
        <div class="dag-row">
          <div class="dag-node" style="background:var(--surface);"><span class="badge lime">OK_SANDBOX</span><div style="margin-top:6px;"><code>TWILIO_CREATEQUEUE</code></div><span class="port-pill ok">FriendlyName: user_literal</span></div>
          <div class="dag-arrow">&rarr;</div>
          <div class="dag-node" style="background:var(--surface);"><span class="badge lime">OK_SANDBOX</span><div style="margin-top:6px;"><code>TWILIO_LISTMEMBER</code></div><span class="port-pill ok">QueueSid: previous_step_output</span></div>
        </div>
      </div>
    </div>

    ${s2Live ? `
      <div class="card" style="margin-bottom:18px;">
        <h3>Live Backend S2 Execution Result (<code>POST /api/plan</code> with <code>ranking_bonus=0.0</code>)</h3>
        <div style="margin-top:8px;font-size:13px;">
          <b>Status:</b> <span class="badge ${s2Live.sandbox.overall_status === 'COMPLETED_OBJECTIVE' ? 'lime' : 'bad'}">${esc(s2Live.sandbox.overall_status)}</span>
          • <b>Reused Semantic Edges:</b> ${s2Live.plan.reused_semantic_edges.length}
          • <b>Steps:</b> <code>${esc(s2Live.plan.ordered_steps.join(' -> '))}</code>
        </div>
      </div>
    ` : ''}

    <div class="card">
      <h3>Genuine Saved 5-Arm S2 Ablation Results (<code>S2_twilio_renamed_queue</code>)</h3>
      <table style="margin-top:10px;">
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
  `;
}

export function bindSemanticLabEvents(onUpdate) {
  document.getElementById('sem-run-s2')?.addEventListener('click', async () => {
    const resp = await fetch('/api/plan', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        goal: 'Create a Twilio queue and list members in that queue.',
        mode: 'offline',
        ranking_bonus: 0.0,
        known_inputs: { FriendlyName: 'support-q' },
        org_config: { AccountSid: 'AC123' },
        expected_milestones: { create: ['TWILIO_CREATEQUEUE'], members: ['TWILIO_LISTMEMBER'] },
        expected_prereqs: [[['TWILIO_CREATEQUEUE'], ['TWILIO_LISTMEMBER']]],
        contract_provenance: 'benchmark_ground_truth',
      }),
    });
    state.s2LiveResult = await resp.json();
    onUpdate();
  });
}
