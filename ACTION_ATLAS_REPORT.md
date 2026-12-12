# Action Atlas — Semantic Action Dependency Compiler

> **Competition Entry:** Subquadratic Contextmaxxing Competition  
> **Primary Model:** `subq-savant-1.4` (`https://api.subq.ai/v1/responses`)  
> **Fallback Entry Preserved:** Rollout Witness (`benchmark/pgroll/`, `benchmark/stage1-rewrite-check/`)

---

## 1. Architecture Overview

Action Atlas separates **offline global semantic graph compilation** (powered by Savant over a loss-aware projected catalog) from **online dependency-aware workflow synthesis and sandbox verification** (powered by deterministic graph closure, topological planning, and stateful contract simulation).

```mermaid
flowchart LR
    A["OpenAPI v2/v3, MCP tools/list, Composio JSON"] --> B["Generic Ingestion (action_atlas/ingest.py)"]
    B --> C["Loss-Aware Signature Projection"]
    C --> D["Savant Focused-Output Compiler (3 Passes, Shared Prefix)"]
    D --> E["Deterministic Graph Assembly & Validation (graph.py)"]
    E --> F["Reusable ActionGraph Artifact (.graph.json)"]
    F --> G["Online Goal Planner & Closure (planner.py)"]
    G --> H["Missing-Input & Prerequisite Detector"]
    H --> I["Stateful Sandbox Simulator (sandbox.py)"]
    F --> J["Interactive Competition UI (server.py / ui/index.html)"]
    I --> J
```

---

## 2. Setup & Reproducible Commands

- **Prerequisites:** Python 3.11+ (standard library only for the core compiler, server, and UI).
- **Run Expanded Unit & Integration Tests (10 tests):**
  ```powershell
  python -m unittest discover -s action_atlas -v
  ```
- **Launch the Competition UI:**
  ```powershell
  python action_atlas/server.py 8765
  ```
  Open `http://127.0.0.1:8765` in your browser. Works offline with the pre-compiled `graph_2376.json` artifact and zero external API credentials.
- **Run Independent Semantic Edge Audit:**
  ```powershell
  python benchmark/action_atlas_v2/semantic_audit.py
  ```

---

## 3. Competition Demo Scenarios

1. **Cross-Platform Engineering Release (`PR → Jira → Slack`):**  
   Goal: *"Find the pull request for branch feat/PROJ-42-fix, merge it, verify merge status, get transitions and transition Jira issue PROJ-42 to Done, and join #deployments to post a Slack message."*  
   Demonstrates cross-platform `branch → issue_key` semantic mapping, conditional prerequisite (`JIRA_GET_TRANSITIONS → JIRA_TRANSITION_ISSUE`), permission prerequisite (`SLACK_CONVERSATIONS_JOIN → SLACK_CHAT_POSTMESSAGE`), and sandbox blocking when prerequisites are omitted.
2. **Held-Out Incident & Billing Recovery (`Stripe → PagerDuty → Twilio`):**  
   Goal: *"List Stripe charges, refund a failed charge, verify the charge status, list PagerDuty services to create an incident, and send an SMS alert via Twilio."*  
   Demonstrates bare-ID REST path dependencies where deterministic `*_id` matching scored `0/17` (`heldout-det-01`).
3. **2,376-Tool Global Catalog Exploration:**  
   Switch between **Service-Level Overview** (6 services: `github`, `stripe`, `pagerduty`, `twilio`, `slack`, `jira`) and **Tool-Level Graph** to inspect cross-platform identity edges (`email` bridging `Stripe ↔ Slack`, `GitHub ↔ Slack`) and explicit `uncertain` markers where org-specific config is required.

---

## 4. Measured Benchmark Results

### A. 100K-Token Controlled Comparison (Repeated Trials, `n=2` per Arm)

| Dataset | Arm | Input Tokens | Output (Reasoning) | Elapsed (s) | Equiv Recall | Cross-Toolkit | Precision | False Traps | Online Workflows |
|---|---|---:|---:|---:|---|---|---|---|---|
| **JGS 100K** (284 tools) | **Full** (`jgs-full-01`) | 70,932 | 17,704 (10,497) | 133.84 | **17/35** (48.6%) | 0/4 | **1.000** | **0/8** | 1/3 |
| **JGS 100K** (284 tools) | **Full** (`jgs-full-02`) | 70,932 | 13,969 (8,936) | 89.94 | **19/35** (54.3%) | **1/4** | **1.000** | **0/8** | **3/3** |
| **JGS 100K** (284 tools) | **Retrieval** (`jgs-ret-01`, Pass 1+2) | 23,986 | 23,922 (14,701) | 167.70 | 7/35 (20.0%) | 0/4 | 0.986 | 1/8 | 2/3 |
| **JGS 100K** (284 tools) | **Retrieval** (`jgs-ret-02`, Pass 1+2) | 23,982 | 26,226 (15,778) | 176.77 | 7/35 (20.0%) | 0/4 | 1.000 | 0/8 | 0/3 |
| **JGS 100K** (284 tools) | **Deterministic** (`jgs-det-01`) | 0 | 0 | <0.1 | 5/35 (14.3%) | 0/4 | 1.000 | 0/8 | 2/3 |
| **Held-Out 100K** (93 tools) | **Oracle** (`heldout-oracle-01`) | 19,102 | 12,508 (9,026) | 97.72 | **15/17** (88.2%) | 1/2 | 0.974 | 1/4 | **2/2** |
| **Held-Out 100K** (93 tools) | **Full** (`heldout-full-01`) | 73,139 | 14,423 (9,513) | 70.78 | **12/17** (70.6%) | 0/2 | 0.983 | 1/4 | 1/2 |
| **Held-Out 100K** (93 tools) | **Full** (`heldout-full-02`) | 73,139 | 14,502 (7,602) | 86.24 | **13/17** (76.5%) | 0/2 | **1.000** | **0/4** | 1/2 |
| **Held-Out 100K** (93 tools) | **Chunk+Linker** (`heldout-chunk-01`) | 77,715 | 28,555 (20,456) | 206.81 | 12/17 (70.6%) | **1/2** | 0.990 | 1/4 | **2/2** |
| **Held-Out 100K** (93 tools) | **Retrieval** (`heldout-ret-01`, Pass 1+2) | 25,727 | 30,397 (21,976) | 219.35 | 8/17 (47.1%) | **1/2** | 0.968 | 1/4 | 1/2 |
| **Held-Out 100K** (93 tools) | **Retrieval** (`heldout-ret-02`, Pass 1+2) | 25,817 | 28,162 (19,163) | 224.79 | 6/17 (35.3%) | 0/2 | 0.972 | 1/4 | 0/2 |
| **Held-Out 100K** (93 tools) | **Deterministic** (`heldout-det-01`) | 0 | 0 | <0.1 | **0/17** (0.0%) | 0/2 | 1.000 | 0/4 | 1/2 |

### B. Loss-Aware Projection & Focused-Output Compilation (Including 2,376 Tools)

| Run ID | Catalog / Scale | Projection | Passes | Total Input Tokens (Cached) | Output (Reasoning) | Elapsed (s) | Compiled Edges (Cross-Toolkit) | Compilation Coverage | Doc-Grounded Rate |
|---|---|---|---|---:|---:|---:|---|---|---|
| `jgs-focused-01` | 284 tools (3 services) | 117.8 KB | 3 | 110,320 (0) | 50,351 (34,778) | 511.57 | 131 (16 uncertain) | 36.97% (105/284) | 1.000 (131/131) |
| `full2376-focused-01` | 2,376 tools (6 services) | 1,242.4 KB (25.5% of 4.87 MB) | 3 | 1,123,712 (0) | 45,702 (40,552) | 711.60 | 35 (**30 cross**, 17 uncertain) | **1.77%** (42/2,376) | 0.800 (28/35) |

**Diagnosis of `full2376-focused-01` Low Coverage (1.77%):**
Inspecting the raw pass outputs (`intra_prereqs`, `cross_platform`, `verify_recover`) confirmed all 3 passes ended with `finish_reason: completed` (`35/36` valid endpoints; `1` rejected hallucinated suffix `PAGERDUTY_CREATEINCIDENTWORKFLOWINSTANCE`). Low yield was caused by **untargeted open-ended selection over 2,376 tools**, where `intra_prereqs` spent `19,442 / 20,216` (`96.2%`) and `verify_recover` spent `14,428 / 14,529` (`99.3%`) of output tokens on reasoning before emitting only 5 and 1 edges respectively, whereas `cross_platform` (guided by an explicit checklist) emitted `30/30` valid edges.

---

### C. Targeted Global-Context & Hybrid 5-Way Comparison (24 Annotated JGS Consumer Tools)

| Mode / Run ID | Input Tokens (Cached) | Output (Reasoning) | Elapsed (s) | Equiv Recall | False Traps | Doc-Grounded Rate | Sandbox Workflows | Coverage Ledger (`compiled / inspected / ingested`) |
|---|---:|---:|---:|---|---|---|---|---|
| **Deterministic** (`jgs-det-01`) | 0 | 0 | <0.1 | 5/35 (14.3%) | 0/8 | 1.000 | 2/3 | 284 / 284 / 284 (638 det edges) |
| **Broad Global** (`jgs-full-02`) | 70,932 (70,912) | 13,969 (8,936) | **89.94** | 19/35 (54.3%) | **0/8** | 1.000 | **3/3** | — (59 savant edges) |
| **Targeted Full** (`jgs-tgt-full-01`) | 110,969 (0) | **19,731** (11,897) | **184.23** | 12/35 (34.3%) | **0/8** | **1.000** | **3/3** | 29 / 27 / 284 (59 savant edges) |
| **Targeted Retrieval** (`jgs-tgt-ret-01`) | 40,536 (13,184) | 32,726 (24,192) | 491.02 | 16/35 (45.7%) | **0/8** | 0.986 | 2/3 | 35 / 99 / 284 (72 ret edges) |
| **Chunk + Linker** (`jgs-chunk-01`) | 83,924 (0) | 64,618 (43,750) | 972.74 | 16/35 (45.7%) | **0/8** | 0.927 | 2/3 | **190** / 284 / 284 (147 chunk + 44 linker) |
| **Hybrid (Det + Savant)** (`jgs-hybrid-01`) | 112,974 (37,376) | 52,039 (34,826) | 885.09 | **29/35 (82.9%)** | 1/8 | **0.997** | **3/3*** | **130** / 284 / 284 (638 det + **122 savant**) |
| **Hybrid Retrieval** (`jgs-hybrid-ret-01`) | 42,821 (0) | 36,037 (22,780) | 309.64 | **30/35 (85.7%)** | **0/8** | **1.000** | **3/3** | 125 / 159 / 284 (638 det + 111 ret) |

*\*Note: `jgs-hybrid-01` originally scored `2/3` workflows before fixing a general planner/sandbox bug where optional/alternative `data_dependency` edges (e.g. `SLACK_CHAT_SCHEDULEMESSAGE -> SLACK_CHAT_POSTMESSAGE` via optional `username`) blocked `wf3`. After the general fix in `planner.py`/`sandbox.py`, `jgs-hybrid-01` passes `3/3` workflows.*

### D. Matched Hybrid Full vs. Hybrid Retrieval on Held-Out Dataset (`Stripe + PagerDuty + Twilio`, 93 Tools)

| Mode / Run ID | Input Tokens | Output (Reasoning) | Elapsed (s) | Equiv Recall | Cross-Toolkit | False Traps | Doc-Grounded Rate | Sandbox Workflows |
|---|---:|---:|---:|---|---|---|---|---|
| **Deterministic** (`heldout-det-01`) | 0 | 0 | <0.1 | 0/17 (0.0%) | 0/2 | 0/4 | 1.000 | 1/2 |
| **Hybrid Full** (`heldout-hybrid-full-01`) | 34,334 | 16,572 (9,764) | **122.93** | **12/17 (70.6%)** | 0/2 | 1/4 | 0.995 | **2/2** |
| **Hybrid Retrieval** (`heldout-hybrid-ret-01`) | 13,478 | 21,505 (15,335) | 245.43 | 8/17 (47.1%) | 0/2 | **0/4** | **1.000** | **2/2** |

### E. Flagship 1.19M-Token Unseen 6-Service Workflow Demonstration (`2,376` Tools)

To test Best Agent Workflow capability at 1M+ authentic tokens without padding, we ran [run_flagship.py](file:///e:/avent/benchmark/action_atlas_v2/run_flagship.py) on an unseen 6-service incident-to-refund objective (`Stripe → PagerDuty → Slack → Jira → Twilio`) over the uncompressed `4.87 MB` `catalog_2376_full.json`:

| Arm / Run ID | Context Bytes (Tools) | Input Tokens | Output (Reasoning) | Elapsed (s) | Valid Tool IDs | Milestones Hit | Prereq Ordering | Doc-Grounded Rate | Sandbox |
|---|---|---:|---:|---:|---|---|---|---|---|
| **Full-Context Savant** (`flagship-full-1m`) | 4,877,224 (2,376) | **1,186,118** | 12,602 (7,766) | 132.88 | **23/23 (100%)** | **8/8 (100%)** | **8/9** (used `STRIPE_GETCHARGESSEARCH`) | **1.000** (19 edges) | **PASS** (22/23 unique) |
| **Strong Retrieval** (`flagship-ret-01`) | 185,478 (58) | 46,073 | 5,662 (2,311) | 44.00 | 3/16 (18.8%) | 2/8 (25%) | 1/9 (11.1%) | 0.000 (10 edges) | 3/3 valid subset |

- `flagship-full-1m` resolved all 6 services end-to-end in a single `132.88s` pass (`STRIPE_GETCHARGESSEARCH → STRIPE_GETCHARGESCHARGE → STRIPE_POSTREFUNDS → STRIPE_GETREFUNDSREFUND`, `PAGERDUTY_LISTSERVICES → PAGERDUTY_LISTONCALLS → PAGERDUTY_GETUSER → PAGERDUTY_GETUSERCONTACTMETHODS → PAGERDUTY_CREATEINCIDENT`, `SLACK_USERS_LOOKUPBYEMAIL → SLACK_CONVERSATIONS_LIST → SLACK_CONVERSATIONS_JOIN → SLACK_CHAT_POSTMESSAGE`, `JIRA_LIST_PROJECTS → JIRA_CREATE_ISSUE`, `TWILIO_LISTACCOUNT → TWILIO_LISTINCOMINGPHONENUMBER → TWILIO_CREATEMESSAGE → TWILIO_FETCHMESSAGE`), and flagged org-dependent assumptions + a real Twilio schema gap (`TWILIO_CREATEMESSAGE` omitting `From`/`MessagingServiceSid`).
- `flagship-ret-01` missed PagerDuty lookup/incident, Slack list/join, Jira, and Twilio message tools in the 2,376-tool catalog, causing 13/16 non-catalog tool IDs.
### F. Production Compiler/Planner Ablation & Stronger Retrieval Validation (`2,376` Tools, ≤12 Live Calls)

We audited `run_flagship.py` and confirmed that `flagship-full-1m` used direct one-shot Savant planning (`steps` emitted directly by Savant) rather than the production `compiler → ActionGraph → planner → sandbox` pipeline. We then built [run_flagship_suite.py](file:///e:/avent/benchmark/action_atlas_v2/run_flagship_suite.py) and ran **10 live calls** across 3 independently annotated objectives (`obj1`: 6 services, `obj2`: 4 services, `obj3`: 3 services) plus 1 unseen reuse objective (`obj4`):

#### 1. Stronger High-Budget Adaptive Service-Aware Retrieval vs. Direct 1.19M-Token Savant

| Objective | Arm | Context Tools | Input Tokens | Output (Reasoning) | Elapsed (s) | Valid Tools | Milestones | Prereq Order | Sandbox |
|---|---|---:|---:|---:|---|---|---|---|---|
| `obj1` (6 svcs) | **Direct Full 1.19M** (`direct-full-obj1`) | 2,376 | 1,184,569 | 8,187 (7,062) | 168.00 | 3/3 (100%) | 1/8 | 2/8 | PASS |
| `obj1` (6 svcs) | **Strong Retrieval 2-Pass** (`strong-ret-obj1`) | 333 → 453 | 294,993 | 9,549 (5,230) | 123.99 | 16/18 (88.9%) | **6/8** | **4/8** | PASS |
| `obj2` (4 svcs) | **Direct Full 1.19M** (`direct-full-obj2`) | 2,376 | 1,184,480 | 2,920 (1,724) | **53.18** | **12/12 (100%)** | **4/4** | **6/6** | **PASS** |
| `obj2` (4 svcs) | **Strong Retrieval 2-Pass** (`strong-ret-obj2`) | 325 → 533 | 285,750 | 10,602 (4,149) | 181.69 | **14/14 (100%)** | **4/4** | **6/6** | **PASS** |
| `obj3` (3 svcs) | **Direct Full 1.19M** (`direct-full-obj3`) | 2,376 | 1,184,472 | 1,953 (637) | 47.63 | **10/10 (100%)** | **4/4** | **3/4** | **PASS** |
| `obj3` (3 svcs) | **Strong Retrieval 2-Pass** (`strong-ret-obj3`) | 232 → 288 | 295,859 | 3,128 (1,169) | **38.97** | 6/6 (100%) | 3/4 | 2/4 | PASS |

#### 2. Production Action Atlas Pipeline Ablation & 0-Token Graph Reuse

| Mode / Run ID | Compile Input (Tools) | Compile Latency | Savant Edges | Plan Latency / Tokens (Per Obj) | `obj1` (6 svc) | `obj2` (4 svc) | `obj3` (3 svc) | `obj4` (Unseen Reuse) |
|---|---|---:|---:|---|---|---|---|---|
| **B. Atlas Deterministic** (`flagship-det-01`) | 0 (2,376) | <0.1s | 0 (4,413 det) | 31–47 ms / **0 tok** | 3/8, 0/8 pre | 2/4, 1/6 pre | 3/4, 0/4 pre | 3/4, 0/5 pre |
| **C. Atlas Hybrid Retrieval** (`atlas-hybrid-ret-01`) | 149,503 (402) | 330.45s (`max_output_tokens`) | 0 (incomplete) | 31–47 ms / **0 tok** | 3/8, 0/8 pre | 2/4, 1/6 pre | 3/4, 0/4 pre | 3/4, 0/5 pre |
| **D. Atlas Hybrid Global 1.19M** (`atlas-global-1m-reuse`) | **1,186,006** (2,376) | **197.13s** | **53** (`0.776` doc) | **31–47 ms / 0 tok** | 3/8, 0/8 pre (`2` savant) | **3/4**, 2/6 pre (`3` savant, **PASS**) | **3/4**, 1/4 pre (`6` savant, **PASS**) | **4/4**, 2/5 pre (**`9` savant / `19` total reused**) |

**Honest Findings & Corrected 6-Status Semantics (`sandbox.py` + `planner.py`):**
- `sandbox.py` now separates `tool_selection_valid`, `required_params_available`, `step_feasibility_ok`, `dependency_and_prereq_satisfied`, `objective_milestones_met`, and `overall_status` (`COMPLETED_OBJECTIVE`, `INCOMPLETE_PLAN`, `BLOCKED_PLAN`, `INVALID_TOOLS`).
- **0-Token Clause-Based Reuse (`atlas-global-1m-clause-reuse`, `15–31 ms`, `0` tokens):** `obj1`: `5/8` milestones, `2/8` prereqs (`INCOMPLETE_PLAN`, `4` Savant edges reused); `obj2`: `3/4` milestones (`INCOMPLETE_PLAN`); `obj3`: `1/4` (`INCOMPLETE_PLAN`); `obj4`: `1/4` (`INCOMPLETE_PLAN`).
- **Compact Graph-Index Savant Resolver + ActionGraph Reuse (`10K–12.4K` tokens — 95x smaller than 1.18M):**
  - `compact-reuse-obj1` (`12,409` in, `19.30s`): **`20/20` valid tools**, **`8/8` milestones across all 6 services** (`objective_milestones_met=True`), `6/8` prereqs ordered, `4` Savant edges reused (`6` total), `overall_status: BLOCKED_PLAN` (`19/20` executed).
  - `compact-reuse-obj4` (`10,066` in, `53.56s`): **`8/8` valid tools**, `3/4` milestones, **`4/5` prereqs ordered**, `4` Savant edges reused (`6` total), `overall_status: INCOMPLETE_PLAN`.
- **Two Clearly Separated Headline Achievements:**
  1. **Direct 1.19M-Token Savant Demonstration (`flagship-full-1m`):** `23/23` valid tool IDs and `8/8` milestones across 6 services in `132.88s` (`1,186,118` input tokens) vs. `3/16` valid IDs and `2/8` milestones for the initial `46K` retrieval baseline.
  2. **Production Action Atlas Compiler & Reusable Graph (`atlas-global-1m`):** One `197.13s` 1.19M-token compilation yielding `53` semantic edges (`+4,413` deterministic edges), reused across objectives with `0` tokens in graph-only mode or `10K–12.4K` tokens in compact goal-resolver mode (`8/8` milestones on 6-service `obj1` in `19.30s`).
- When given a fair ~290K-token, 2-round service-aware + dependency-expanded budget, **strong retrieval (`strong-ret-obj1/2`) is genuinely competitive** (`6/8` on `obj1`, `4/4` on `obj2`, `3/4` on `obj3`), while `atlas-hybrid-ret-01` failed with `max_output_tokens` at `330.45s`.

**Isolated Long-Context Finding (Honest Assessment):**
- On **JGS 100K**, `jgs-hybrid-ret-01` (`30/35`, `309.64s`) matched/slightly exceeded `jgs-hybrid-01` (`29/35`, `885.09s`) because 99 retrieved tools captured the lexically cohesive Jira/Slack/GitHub neighborhood. Thus, **JGS hybrid alone does not prove long-context superiority**.
- On **Held-Out 100K** (bare-ID REST APIs across Stripe, PagerDuty, and Twilio with low lexical overlap), **Hybrid Full (`12/17`, `122.93s`) outperformed Hybrid Retrieval (`8/17`, `245.43s`) by +23.5 percentage points in half the latency**.
- On **non-hybrid 250K scale** (`691` tools), **Full-Context (`10/20`) outperformed 2-pass retrieval (`1/20`) by 10x**.

---

## 5. Verification, Epistemic Boundaries & Limitations

- **Four Distinct Correctness Metrics (Never Conflated):**
  1. **Structural validity:** Both endpoints exist in the catalog and are not in `negative_traps`.
  2. **Documentation-grounded validity (`semantic_audit.py`):** Cited `evidence` and `field` tokens appear in the source/target tool schemas or descriptions (`doc_grounded_rate`: `0.997` on `jgs-hybrid-01`, `0.800` on `full2376-focused-01`). This is **not** human ground-truth semantic precision on unannotated edges.
  3. **Independently annotated correctness:** Recall and false-trap checks measured strictly against `gt_jgs.json` and `gt_heldout.json`.
  4. **Sandbox-executed feasibility (`planner.py` / `sandbox.py`):** Audited line-by-line to confirm zero hardcoded providers, zero benchmark workflow leakage, and zero live external mutations; verifies contractual graph-level feasibility rather than live third-party HTTP execution.
- **Unit & Integration Tests:** `python -m unittest discover -s action_atlas -v` → **11/11 passed** (`2.29s`).
- **Limitations:**
  1. Multi-minute passes saw `0` `cached_tokens` on `jgs-focused-01` and `full2376-focused-01`, whereas immediate consecutive batches (`jgs-hybrid-01_b1`: `37,376/37,650`, `jgs-full-02`: `70,912/70,932`) achieved >99% prompt cache hits.
  2. `full2376-focused-01` compiled only `42/2,376` tools (`1.77%`) in 3 untargeted passes; scaling full coverage to 2,376 tools requires running `compile_hybrid()` with deterministic schema coverage + targeted Savant batches.
