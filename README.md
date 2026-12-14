# Action Atlas — Universal Semantic Action Dependency Compiler

**Subquadratic Contextmaxxing Competition Entry (`Best Agent Workflow`)**  
**Primary Model:** `subq-savant-1.4` (`https://api.subq.ai/v1/responses`)  
**Zero-Dependency Runtime:** Python 3.11+ standard library only (no `pip install` required)

---

## Overview & Problem Statement

AI agents operating across large multi-service tool ecosystems (`2,376` tools across GitHub, Stripe, PagerDuty, Twilio, Slack, and Jira) fail when deterministic schema matching (`*_id == *_id`) misses **renamed identifiers** (e.g., Twilio `sid` → `QueueSid`), **conditional/permission prerequisites** (`SLACK_CONVERSATIONS_JOIN` before `SLACK_CHAT_POSTMESSAGE`), and **resource-type boundaries** (bare `id` collisions).

**Action Atlas** separates **one-time offline global semantic compilation** (using Savant's million-token context window over the full catalog) from **zero-token online workflow synthesis, user-confirmable objective contracts, typed parameter binding, and stateful sandbox simulation**.

```mermaid
flowchart LR
    A["OpenAPI / MCP / Catalog JSON"] --> B["Generic Ingestion (ingest.py)"]
    B --> C["Deterministic Schema + 1.19M Savant Global Compile"]
    C --> D["Persistent ActionGraph (atlas-global-1m.graph.json)"]
    D --> E["User-Confirmable Objective Contract (planner.py)"]
    E --> F["Cycle-Safe DAG & Typed Parameter Bindings"]
    F --> G["7-Status Contract Sandbox Simulator (sandbox.py)"]
```

---

## Quickstart (No API Key Required)

1. **Prerequisites:** Python 3.11+ (standard library only).
2. **Run Automated Regression Suite (26 tests):**
   ```powershell
   python -m unittest discover -s action_atlas -v
   ```
3. **Launch the Web UI (Works 100% Offline):**
   ```powershell
   python action_atlas/server.py 8775
   ```
   Open `http://127.0.0.1:8775` in your browser. By default, the server loads `atlas_global_1m` (`2,376` tools, `4,466` edges).
4. **Optional Live Savant Mode:** Click **Settings** in the top bar and paste a `SUBQ_API_KEY` (kept strictly in browser memory, never persisted to disk), or set `SUBQ_API_KEY` in `.env` (excluded from git).

---

## Savant Integration & Persistent Graph Reuse

- **One-Time Global Compilation (`atlas-global-1m`):** `subq-savant-1.4` ingested all `2,376` tools (`1,186,006` input tokens, `22,048` output / `18,008` reasoning tokens, `197.13s`), producing `53` Savant semantic relationships merged with `4,413` deterministic schema edges (`4,466` total edges across `515` connected tools).
- **Important Epistemic Disclosure:** Not all `4,466` relationships are independently verified by human ground truth. On the `53` Savant edges, `35/53` (`0.660`) pass strict dual-endpoint field matching (`2` Twilio renamed-ID edges verified in full schemas + `16` Jira/GitHub edges classified as `inferred_requires_confirmation` due to generic `{data, error, successful}` output wrappers), and `42/53` (`0.792`) pass token/schema overlap in `semantic_audit.py`. Aggregate grounding (`4,448/4,466 = 0.996`) includes the `4,413` deterministic edges.
- **Persistent Reuse:** Once compiled into `atlas-global-1m.graph.json`, Workflow Studio and Semantic Lab reuse the graph at **0 online tokens** (offline planner) or **~10K–12.4K tokens** (compact graph-index Savant goal resolver).

---

## Interactive Demonstrations

1. **Signature `S2` Semantic Dependency Experiment (`#semantic`):**
   - Objective: *"Create a Twilio queue and list members in that queue."* (`TWILIO_CREATEQUEUE` outputs `sid`; `TWILIO_LISTMEMBER` requires `QueueSid`).
   - Run with `ranking_bonus=0.0`: **Enabled** → `COMPLETED_OBJECTIVE` (`2/2` simulated ok, `QueueSid` bound via `previous_step_output`); **Removed** → `BLOCKED_PLAN` (`1/2`, `QueueSid` missing); **Restored** → `COMPLETED_OBJECTIVE` (`2/2`).
   - *Scope note:* `S2` establishes reusable semantic relationship utility (`:sid -> QueueSid`), **not** that million-token context was strictly required to discover that single relationship.
2. **Flagship 6-Service Workflow (`obj1` in `#benchmark`):**
   - `compact-reuse-obj1` (repaired simulation with fictional `org_config` incl. `project_id="10000"`): **`20/20` steps simulated ok**, `8/8` milestones, `0` missing inputs.
   - **Exact-endpoint score (preserved):** `6/8` prerequisites → `INCOMPLETE_PLAN`.
   - **`EQUIVALENCE_REGISTRY_V1`:** `8/8` prerequisites → `COMPLETED_OBJECTIVE` (`STRIPE_POSTCHARGESCHARGEREFUNDS` ≡ `STRIPE_POSTREFUNDS` on `Refund` output; `STRIPE_POSTCHARGESCHARGEREFUND` excluded because it returns `Charge`).
3. **Custom Catalog Import (`#import`):** Paste or upload any OpenAPI v2/v3, MCP `tools/list`, or catalog JSON to compile an isolated `custom:*` graph without overwriting `atlas_global_1m`.

---

## Actual 5-Arm Causal Ablation Summary (`S1`, `S2`, `S3`)

| Arm | `S1` (Twilio Media) | `S2` (Twilio Queue) | `S3` (Cond Auth) | Total | Mechanism |
|---|---|---|---|---|---|
| `A_det_v1` (`4,413` edges) | `BLOCKED_PLAN` | `BLOCKED_PLAN` | `BLOCKED_PLAN` | `0/3` | Deterministic field match only |
| `B_det_v2` (`33,540` nested edges) | `BLOCKED_PLAN` | `BLOCKED_PLAN` | `BLOCKED_PLAN` | `0/3` | Nested schema paths only |
| `C_savant_global` (`4,466` edges) | **`COMPLETED_OBJECTIVE`** | **`COMPLETED_OBJECTIVE`** | **`COMPLETED_OBJECTIVE`** | **`3/3`** | Savant edges + ranking |
| `D_savant_edge_removed` | `BLOCKED_PLAN` | `BLOCKED_PLAN` | `BLOCKED_PLAN` | `0/3` | Relevant Savant edge(s) removed |
| `E_savant_no_rank_bonus` (`bonus=0`) | `BLOCKED_PLAN` | **`COMPLETED_OBJECTIVE`** | `BLOCKED_PLAN` | `1/3` | Proves `S2` is pure dependency discovery; `S3` is ranking prior |

*(Arm F — Compact Savant-assisted planning — was not run on `S1`–`S3` and is not fabricated.)*

---

## Known Limitations

- **Symbolic Contract Simulation Only:** No real third-party HTTP mutations, OAuth flows, or live provider validations are executed.
- **Single-User Local Server:** Designed for local single-user evaluation (`127.0.0.1`), not multi-tenant production deployment.
- **Partial Catalog Connectivity:** `515/2,376` tools are connected in `atlas_global_1m`; comprehensive 2,376-tool semantic coverage requires additional targeted compilation passes.

---

## Licensing & Attribution

- Original Action Atlas source code (`action_atlas/`, original scripts in `benchmark/action_atlas*/`) is licensed under the MIT License ([LICENSE](file:///e:/avent/LICENSE)).
- Third-party OpenAPI specs and benchmark corpora remain subject to their upstream terms; see [NOTICE.md](file:///e:/avent/NOTICE.md).
