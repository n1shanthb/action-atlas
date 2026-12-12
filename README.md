# Action Atlas — Universal Semantic Action Dependency Compiler

**Subquadratic Contextmaxxing Competition Entry (Architecture Frozen)**  
**Primary Model:** `subq-savant-1.4` (`https://api.subq.ai/v1/responses`)  
**Fallback Entry Preserved:** Rollout Witness (`benchmark/pgroll/`, `benchmark/stage1-rewrite-check/`)

---

## Architecture

Action Atlas separates **offline hybrid semantic graph compilation** from **online dependency-aware workflow synthesis and stateful sandbox verification**:

1. **Generic Ingestion (`action_atlas/ingest.py`):** Normalizes OpenAPI v2/v3, MCP `tools/list`, and Composio-style catalogs into a unified `ToolNode` schema with loss-aware signature projection (`project_signature()`), reducing `2,376` tools across 6 services (`github`, `stripe`, `pagerduty`, `twilio`, `slack`, `jira`) from `4.87 MB` to `1.24 MB` (`25.5%`). No providers or dependency rules are hardcoded.
2. **Hybrid Compiler (`action_atlas/compiler.py`, `action_atlas/graph.py`):**
   - **Deterministic Schema Pass (`compile_deterministic`):** Extracts straightforward same-toolkit `*_id`/`*_key` schema matches (`source_mechanism="deterministic_schema"`).
   - **Savant Global Semantic Refinement (`compile_hybrid`):** Gives Savant the complete global projected catalog plus deterministic candidates and assigns explicit batches of consumer tools to discover cross-platform identity resolution, bare-ID mappings, conditional/permission prerequisites, verification actions, and compensation links (`source_mechanism="savant_hybrid_refinement"`).
   - **Coverage Ledger (`ActionGraph.coverage_ledger`):** Tracks `tools_ingested`, `targets_assigned`, `tools_inspected`, `tools_compiled`, `tools_with_validated_dependencies`, `tools_with_uncertain_relationships`, and `edges_by_mechanism`.
3. **Online Workflow Planner & Stateful Sandbox (`action_atlas/planner.py`, `action_atlas/sandbox.py`):**
   - Retrieves relevant subgraphs via keyword scoring + `ActionGraph.closure()`, adds mandatory state/permission prerequisites and missing required inputs, topologically orders steps, and executes plans in a zero-mutation stateful contract sandbox.
4. **Interactive Competition UI (`action_atlas/server.py`, `action_atlas/ui/index.html`):** Goal-driven workflow synthesis, service-level and tool-level graph explorer, evidence/uncertainty inspector, compilation coverage metrics, and live benchmark dashboard.

---

## Setup & Launch Commands

- **Prerequisites:** Python 3.11+ (standard library only for core compiler, server, and UI).
- **Run Unit & Integration Tests (11 tests):**
  ```powershell
  python -m unittest discover -s action_atlas -v
  ```
- **Run Independent Documentation-Grounding Audit:**
  ```powershell
  python benchmark/action_atlas_v2/semantic_audit.py
  ```
- **Launch the Competition UI:**
  ```powershell
  python action_atlas/server.py 8765
  ```
  Open `http://127.0.0.1:8765`. Works completely offline using the compiled `jgs-hybrid-01.graph.json` artifact with zero live credentials or external mutations.

---

## Competition Demo Walkthrough (Actual Compiled Artifacts)

1. **Evaluated Hybrid Graph vs. 1.19M-Token Flagship Workflow:** By default, the UI loads the evaluated 284-tool hybrid graph (`jgs-hybrid-01.graph.json`: `760` edges = `638` deterministic + `122` Savant refinement edges across Jira, GitHub, and Slack). For the **1.19M-token flagship benchmark** (`flagship-full-1m`), Savant ingested all `2,376` uncompressed tools (`1,186,118` input tokens, `132.88s`) and synthesized a `23`-step, `8/8`-milestone cross-platform workflow across Stripe, PagerDuty, Slack, Jira, and Twilio (`100%` valid tool IDs vs. `3/16` for retrieval).
2. **Why Structural Matching Alone Fails:** Deterministic matching (`jgs-det-01`) scores `5/35` (14.3%) on Jira/GitHub/Slack and `0/17` (0.0%) on Stripe/PagerDuty/Twilio because bare IDs (`id`, `ts`, `channel`, `charge`) and cross-platform links (`branch → issue_key`, `email → account_id`) do not share `*_id` field names.
3. **Evidence & Uncertainty Inspection:** Inspect `certainty` (`confirmed` / `inferred` / `uncertain`), `evidence`, `transformation`, and `condition` on every edge in the drawer.
4. **Goal-Driven Workflow Synthesis & Sandbox Execution:** Select a preset (e.g., **PR → Jira → Slack**), view automatically added prerequisites (`JIRA_GET_TRANSITIONS`, `SLACK_CONVERSATIONS_JOIN`), missing required inputs, and the step-by-step `OK_SANDBOX` / `BLOCKED` trace.

---

## Sandbox Model & Limitations

- **What the Sandbox Models:** Contractual graph-level feasibility—checking that `conditional_prerequisite` and `permission_state_prerequisite` edges have executed (or their state token is present) and that required `input_schema` parameters on `data_dependency` / `semantic_id_mapping` edges are produced by prior steps or `initial_context`.
- **What Requires Real Provider Evidence:** Live OAuth scopes, workspace-specific custom fields, rate limits, and actual HTTP side effects are **not** executed in the sandbox; org-dependent cross-platform mappings are tagged `certainty="uncertain"`.
- **No Credentials Included:** All submission artifacts are free of API keys; keep `.env` out of any shared bundle.
