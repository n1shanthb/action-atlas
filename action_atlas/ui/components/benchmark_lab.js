import { esc, state } from './state.js';

export function renderBenchmarkLab() {
  const b = state.benchmarks || {};
  const fs = b.flagship_simulation;
  const ab = b.causal_ablation_5_arms || [];
  const sd = b.semantic_diagnostics;
  const runs = (b.runs || []).filter(r => !state.benchFilter || r.experiment_type === state.benchFilter);

  return `
    <div class="view-header">
      <div>
        <span class="eyebrow">Reproducible Evidence • Zero Fabricated Metrics</span>
        <h2>Benchmark <em class="accent">Laboratory</em></h2>
      </div>
      <select id="bm-filter" style="max-width:260px;">
        <option value="">All Experiment Types</option>
        ${['direct_savant_flagship', 'global_atlas_compile', 'offline_graph_reuse', 'compact_savant_reuse', 'strong_adaptive_retrieval', 'deterministic_compile'].map(t => `<option value="${t}" ${state.benchFilter === t ? 'selected' : ''}>${t}</option>`).join('')}
      </select>
    </div>

    ${fs ? `
      <div class="card lilac" style="margin-bottom:18px;">
        <h3>Flagship 6-Service Simulation (<code>${esc(fs.run_id)}</code>)</h3>
        <div class="grid-3" style="margin-top:12px;">
          <div><div class="muted" style="font-size:11px;">OFFLINE COMPILE</div><b>${fs.initial_compile_tokens.toLocaleString()} tok</b> (${fs.initial_compile_elapsed_s}s)</div>
          <div><div class="muted" style="font-size:11px;">ONLINE PLAN</div><b>${fs.online_plan_tokens.toLocaleString()} tok</b> • ${fs.steps_successfully_simulated}/${fs.steps_total} sim ok</div>
          <div>
            <span class="badge bad">Exact: ${esc(fs.exact_overall_status)} (${fs.exact_prereqs_hit}/${fs.prereqs_total})</span>
            <span class="badge lime">Equiv v1: ${esc(fs.equiv_overall_status)} (${fs.equiv_prereqs_hit}/${fs.prereqs_total})</span>
          </div>
        </div>
        <p class="muted" style="font-size:12px;margin:10px 0 0;">${esc(fs.equivalence_note)}</p>
      </div>
    ` : ''}

    <div class="card" style="margin-bottom:18px;">
      <h3>5-Arm Causal Ablation (S1, S2, S3)</h3>
      <p class="muted" style="font-size:12px;margin:4px 0 10px;">${esc(b.unreported_sixth_arm_note || '')}</p>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Objective</th><th>Mechanism</th><th>Arm</th><th>Status</th><th>Milestones</th><th>Prereqs</th><th>Sim OK</th><th>Missing</th><th>Sem Edges</th></tr></thead>
          <tbody>
            ${ab.map(r => `
              <tr>
                <td><code>${esc(r.objective_id)}</code></td>
                <td class="muted" style="font-size:11.5px;">${esc(r.mechanism_classification)}</td>
                <td><code>${esc(r.arm)}</code></td>
                <td><span class="badge ${r.overall_status === 'COMPLETED_OBJECTIVE' ? 'lime' : 'bad'}">${esc(r.overall_status)}</span></td>
                <td>${esc(r.milestones)}</td><td>${esc(r.prereqs)}</td><td>${esc(r.simulated_ok)}</td>
                <td>${r.missing_inputs}</td><td>${r.semantic_edges_used}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>

    ${sd ? `
      <div class="card" style="margin-bottom:18px;">
        <h3>18 Savant Edges Failing Strict Dual-Endpoint Match (${sd.strict_dual_endpoint_verified}/${sd.semantic_only_total} strict vs. ${sd.semantic_audit_token_verified}/${sd.semantic_only_total} audit)</h3>
        <div class="table-wrap" style="margin-top:10px;">
          <table>
            <thead><tr><th>From &rarr; To</th><th>Field</th><th>Evidence</th><th>Src Output</th><th>Dst Input</th><th>Classification</th></tr></thead>
            <tbody>
              ${(sd.failing_strict_edges || []).map(e => `
                <tr>
                  <td><code>${esc(e.from)}</code> &rarr; <code>${esc(e.to)}</code></td>
                  <td><code>${esc(e.field)}</code></td><td><code>${esc(e.evidence)}</code></td>
                  <td>${e.src_out_verified ? 'Yes' : 'No (wrapper)'}</td><td>${e.dst_in_verified ? 'Yes' : 'No'}</td>
                  <td><span class="badge ${e.classification === 'valid_renamed_identifier' ? 'lime' : 'warn'}">${esc(e.classification)}</span></td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>
      </div>
    ` : ''}

    <div class="card">
      <h3>Normalized Benchmark Runs (${runs.length})</h3>
      <div class="table-wrap" style="margin-top:10px;">
        <table>
          <thead><tr><th>Suite</th><th>Run ID</th><th>Type</th><th>Input Tok</th><th>Out (Reas)</th><th>Elapsed</th><th>Recall / Milestones</th><th>Workflow</th></tr></thead>
          <tbody>
            ${runs.map(r => `
              <tr>
                <td>${esc(r.suite)}</td>
                <td><code>${esc(r.run_id)}</code> ${r.is_standalone_direct ? '<span class="badge warn">STANDALONE DIRECT</span>' : ''}</td>
                <td>${esc(r.experiment_type)}</td>
                <td>${(r.input_tokens || 0).toLocaleString()}</td>
                <td>${(r.output_tokens || 0).toLocaleString()} (${(r.reasoning_tokens || 0).toLocaleString()})</td>
                <td>${r.elapsed_s}s</td>
                <td>${esc(r.recall_display)}</td>
                <td>${esc(r.workflow_display)}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

export function bindBenchmarkEvents(onUpdate) {
  document.getElementById('bm-filter')?.addEventListener('change', e => {
    state.benchFilter = e.target.value;
    onUpdate();
  });
}
