# Action Atlas

### Compile the tool universe. Plan with precision.

AI agents can access thousands of tools. But knowing which tools exist doesn't mean knowing how they work together.

A tool returns `sid`. Another requires `QueueSid`. Both refer to the same resource, yet conventional schema matching misses the connection.

**Action Atlas turns massive tool catalogs into persistent, reusable semantic dependency graphs using SubQ Savant.**

Compile the catalog once. Discover hidden relationships. Generate dependency-aware workflows. Verify them in a local sandbox.

**2,376 tools · 6 ecosystems · 1.19M compilation input tokens · 4,466 graph relationships**

[Quickstart](#quickstart) · [The experiment](#one-relationship-changes-everything) · [Evidence & Benchmarks](#measured-technical-contribution) · [Architecture](#architecture) · [Full Report](ACTION_ATLAS_REPORT.md)

---

## One relationship changes everything

Consider a simple Twilio workflow:

1. Create a queue.
2. List the members of that queue.

The first operation, `TWILIO_CREATEQUEUE`, returns a resource identifier named `sid`.

The second, `TWILIO_LISTMEMBER`, requires that identifier as `QueueSid`.

Structural matching alone fails to connect them.

Savant identifies the semantic relationship between these differently named parameters and stores it in the compiled Action Atlas graph.

```text
TWILIO_CREATEQUEUE                 TWILIO_LISTMEMBER
       │                                  │
       └── sid ── semantic mapping ──► QueueSid
```

We tested the same objective, selected tools, fictional configuration and local simulator with the relationship enabled, removed and restored.

| Configuration | Simulated steps | Result |
|---|---:|---|
| Semantic relationship enabled | 2/2 | `COMPLETED_OBJECTIVE` |
| Relationship removed | 1/2 | `BLOCKED_PLAN` |
| Relationship restored | 2/2 | `COMPLETED_OBJECTIVE` |

Ranking bonuses (`ranking_bonus=0.0`) were disabled throughout this isolated experiment.

The difference was one semantic dependency, not a different tool selection or a different objective.

This demonstrates the practical value of persisting model-discovered relationships as reusable workflow infrastructure. It does not establish that million-token context was strictly necessary to discover this individual mapping.

---

## Why Action Atlas exists

Most agent frameworks focus on selecting tools and generating actions at runtime.

However, tool descriptions alone do not explicitly encode every dependency between operations:

- Differently named resource identifiers.
- Required state transitions.
- Nested response fields.
- Conditional prerequisites.
- Permission requirements.
- Ambiguous parameter bindings.

As tool ecosystems grow, reconstructing these relationships for every workflow becomes increasingly cumbersome.

Action Atlas introduces a separate compilation layer.

Instead of rediscovering tool relationships for every request, it compiles a persistent dependency graph that subsequent workflows can query and reuse.

The result is an inspectable intermediate representation between tool catalogs and agent workflow planning.

---

## Powered by SubQ Savant

We compiled a catalog of **2,376 tools** across six real service ecosystems.

| Ecosystem | Tools |
|---|---:|
| GitHub | 893 |
| Stripe | 612 |
| PagerDuty | 473 |
| Twilio | 197 |
| Slack | 174 |
| Jira | 27 |
| **Total** | **2,376** |

The global semantic compilation provided Savant (`subq-savant-1.4`) with the complete projected catalog and deterministic relationship candidates.

### Recorded global compilation (`atlas-global-1m`)

| Metric | Result |
|---|---:|
| Model | `subq-savant-1.4` |
| Compilation input tokens | 1,186,006 |
| Output tokens | 22,048 |
| Reasoning tokens (included in output) | 18,008 |
| Compilation latency | 197.13 seconds |
| Deterministic relationships | 4,413 |
| Savant-derived relationships | 53 |
| **Total graph relationships** | **4,466** (across 515 connected tools) |

The resulting graph is persisted locally (`atlas-global-1m.graph.json`) and used by the actual workflow planner.

Savant's contribution is not limited to generating a single workflow. Its semantic findings become structured relationships that can be inspected, tested, removed and reused. Subsequent offline planning requires zero additional model inference.

> **Epistemic disclosure:** Not all `4,466` relationships are independently verified by human ground truth. On the `53` Savant edges, `35/53` (`0.660`) pass strict dual-endpoint field matching (`2` Twilio renamed-ID edges verified in full schemas + `16` Jira/GitHub edges classified as `inferred_requires_confirmation` due to generic `{data, error, successful}` output wrappers), and `42/53` (`0.792`) pass token/schema overlap in `semantic_audit.py`. Aggregate grounding (`4,448/4,466 = 0.996`) includes the `4,413` deterministic edges.

---

## Explore the product

### Global Atlas Explorer

Explore six service ecosystems through an interactive dependency graph. Inspect tool neighborhoods, semantic relationships, deterministic dependencies, resource mappings and the evidence supporting individual edges. Filter the graph by relationship type and certainty rather than navigating an undifferentiated collection of thousands of tools.

### Workflow Studio

Describe a workflow in natural language. Review and confirm its objective contract, supply fictional inputs and inspect the generated plan. Action Atlas resolves dependencies, adds required prerequisites, orders operations and simulates their contractual execution. Every result exposes completed steps, unresolved inputs and objective-level status.

### Semantic Laboratory

Reproduce the Twilio identifier-mapping experiment (`S2`). Inspect the difference between structural schema matching and Savant-enriched dependency resolution. Compare successful and blocked simulations while keeping the underlying objective and tools fixed.

### Benchmark Lab

Explore recorded compilation artifacts, controlled ablations, historical workflow comparisons and relationship-grounding results. Distinguish measured provider inference from local recomputation.

### Custom Catalogs

Import your own OpenAPI v2/v3, MCP `tools/list` or compatible tool specifications. Normalize them into the unified tool representation, compile deterministic relationships and explore or simulate workflows against the resulting isolated `custom:*` graph. Optional Savant integration supports semantic refinement.

---

## Measured technical contribution

> For complete per-trial measurements, 100K/250K/1.19M logs, stronger retrieval comparisons, and verification methodology, see **[ACTION_ATLAS_REPORT.md](ACTION_ATLAS_REPORT.md)**.

### 1. Five-arm causal ablation (`S1`, `S2`, `S3`)

We evaluated five configurations across three targeted diagnostic workflows:

| Configuration | `S1` (Twilio Media) | `S2` (Twilio Queue) | `S3` (Cond Auth) | Completed |
|---|---|---|---|---:|
| Original deterministic graph (`A_det_v1`, 4,413 edges) | `BLOCKED_PLAN` | `BLOCKED_PLAN` | `BLOCKED_PLAN` | 0/3 |
| Enhanced deterministic graph (`B_det_v2`, 33,540 nested edges) | `BLOCKED_PLAN` | `BLOCKED_PLAN` | `BLOCKED_PLAN` | 0/3 |
| Savant-enriched graph (`C_savant_global`, 4,466 edges) | **`COMPLETED_OBJECTIVE`** | **`COMPLETED_OBJECTIVE`** | **`COMPLETED_OBJECTIVE`** | **3/3** |
| Relevant semantic edges removed (`D_savant_edge_removed`) | `BLOCKED_PLAN` | `BLOCKED_PLAN` | `BLOCKED_PLAN` | 0/3 |
| Savant without ranking bonus (`E_savant_no_rank_bonus`, `bonus=0`) | `BLOCKED_PLAN` | **`COMPLETED_OBJECTIVE`** | `BLOCKED_PLAN` | 1/3 |

The enhanced deterministic baseline contained `33,540` relationships—nearly 8x more than the `4,466`-edge Savant-enriched graph—yet failed `0/3` on these diagnostics.

- **S1:** Combined semantic dependency and ranking improvement.
- **S2:** Pure semantic dependency discovery with ranking bonuses disabled (`0.0`).
- **S3:** Tool-ranking improvement.

*(Arm F — Compact Savant-assisted planning — was not run on `S1`–`S3` and is not fabricated. These are targeted diagnostic experiments, not a statistically representative held-out benchmark.)*

### 2. Held-out bare-ID dataset (`Stripe + PagerDuty + Twilio`, 93 tools)

On bare-ID REST APIs with low lexical overlap (where deterministic `*_id` matching scored `0/17`), full-context Savant outperformed retrieval across both standalone and hybrid settings (see [ACTION_ATLAS_REPORT.md §4.A & §4.D](ACTION_ATLAS_REPORT.md#4-measured-benchmark-results)):

| Mode / Run ID | Input Tokens | Output (Reasoning) | Elapsed (s) | Equiv Recall | False Traps | Doc-Grounded | Sandbox Workflows |
|---|---:|---:|---:|---|---|---|---|
| **Deterministic** (`heldout-det-01`) | 0 | 0 | <0.1 | 0/17 (0.0%) | 0/4 | 1.000 | 1/2 |
| **Hybrid Full** (`heldout-hybrid-full-01`) | 34,334 | 16,572 (9,764) | **122.93** | **12/17 (70.6%)** | 1/4 | 0.995 | **2/2** |
| **Hybrid Retrieval** (`heldout-hybrid-ret-01`) | 13,478 | 21,505 (15,335) | 245.43 | 8/17 (47.1%) | **0/4** | **1.000** | **2/2** |

*(Full 100K-token `n=2` trial tables for both JGS and Held-Out datasets, plus the 250K-scale 10x result `10/20` vs `1/20`, are in [ACTION_ATLAS_REPORT.md](ACTION_ATLAS_REPORT.md).)*

### 3. Flagship 1.19M-token unseen 6-service demonstration (`2,376` tools)

On an unseen 6-service incident-to-refund objective (`Stripe → PagerDuty → Slack → Jira → Twilio`) over the uncompressed `4.87 MB` `catalog_2376_full.json` ([ACTION_ATLAS_REPORT.md §4.E](ACTION_ATLAS_REPORT.md#e-flagship-119m-token-unseen-6-service-workflow-demonstration-2376-tools)):

| Arm / Run ID | Context Bytes (Tools) | Input Tokens | Output (Reasoning) | Elapsed (s) | Valid Tool IDs | Milestones Hit | Prereq Ordering |
|---|---|---:|---:|---:|---|---|---|
| **Full-Context Savant** (`flagship-full-1m`) | 4,877,224 (2,376) | **1,186,118** | 12,602 (7,766) | 132.88 | **23/23 (100%)** | **8/8 (100%)** | **8/9** |
| **Initial Retrieval** (`flagship-ret-01`) | 185,478 (58) | 46,073 | 5,662 (2,311) | 44.00 | 3/16 (18.8%) | 2/8 (25%) | 1/9 (11.1%) |

*(When given a larger ~290K-token 2-pass adaptive service-aware budget in follow-up testing, strong retrieval became competitive on `4/4` `obj2` and `6/8` `obj1`; see [ACTION_ATLAS_REPORT.md §4.F](ACTION_ATLAS_REPORT.md#f-production-compilerplanner-ablation--stronger-retrieval-validation-2376-tools-12-live-calls).)*

### 4. Production pipeline ablation & graph reuse

Once compiled (`atlas-global-1m`, `197.13s`), the persistent graph is reused across objectives at **0 online tokens** (offline planner, `31–47 ms`) or **~10K–12.4K tokens** (compact graph-index Savant goal resolver, **95x smaller** than `1.18M`):

| Mode / Run ID | Compile Input (Tools) | Compile Latency | Savant Edges | Plan Latency / Tokens | `obj1` (6 svc) | `obj2` (4 svc) | `obj3` (3 svc) | `obj4` (Unseen Reuse) |
|---|---|---:|---:|---|---|---|---|---|
| **Atlas Deterministic** (`flagship-det-01`) | 0 (2,376) | <0.1s | 0 (4,413 det) | 31–47 ms / **0 tok** | 3/8, 0/8 pre | 2/4, 1/6 pre | 3/4, 0/4 pre | 3/4, 0/5 pre |
| **Atlas Hybrid Retrieval** (`atlas-hybrid-ret-01`) | 149,503 (402) | 330.45s (`max_output_tokens`) | 0 (incomplete) | 31–47 ms / **0 tok** | 3/8, 0/8 pre | 2/4, 1/6 pre | 3/4, 0/4 pre | 3/4, 0/5 pre |
| **Atlas Hybrid Global 1.19M** (`atlas-global-1m-reuse`) | **1,186,006** (2,376) | **197.13s** | **53** | **31–47 ms / 0 tok** | 3/8, 0/8 pre (`2` savant) | **3/4**, 2/6 pre (`3` savant) | **3/4**, 1/4 pre (`6` savant) | **4/4**, 2/5 pre (**9 savant / 19 reused**) |

### 5. Multi-service flagship workflow (repaired simulation)

In the repaired flagship simulation (`compact-reuse-obj1`, `12,409` input tokens, `19.30s`) with fictional `org_config` (including `project_id="10000"`):

| Metric | Result |
|---|---:|
| Successfully simulated steps | 20/20 |
| Objective milestones | 8/8 |
| Missing required inputs | 0 |
| Blocked steps | 0 |
| Semantic-equivalence prerequisites (`EQUIVALENCE_REGISTRY_V1`) | 8/8 (`COMPLETED_OBJECTIVE`) |
| Exact-endpoint prerequisites (preserved) | 6/8 (`INCOMPLETE_PLAN`) |

Both interpretations are preserved (`STRIPE_POSTCHARGESCHARGEREFUNDS` ≡ `STRIPE_POSTREFUNDS` on `Refund` output; `STRIPE_POSTCHARGESCHARGEREFUND` excluded because it returns `Charge`). All execution uses fictional configuration with zero live external mutations.

---

## Architecture

Action Atlas separates semantic compilation from workflow synthesis and verification.

```mermaid
flowchart TD
    A[OpenAPI / MCP / Tool catalogs] --> B[Generic ingestion]
    B --> C[Unified tool representation]
    C --> D[Deterministic schema compiler]
    C --> E[Savant global semantic refinement]
    D --> F[Persistent ActionGraph]
    E --> F
    F --> G[Dependency-aware planner]
    H[Natural-language objective] --> I[Objective contract]
    I --> G
    G --> J[Typed parameter bindings]
    J --> K[Stateful contract sandbox]
    K --> L[Completed / Incomplete / Blocked]
    F --> M[Interactive Atlas Explorer]
```

1. **Generic ingestion (`ingest.py`):** Normalize heterogeneous tool specifications into a unified `ToolNode` representation preserving identifiers, required inputs, output schemas, descriptions and resource semantics.
2. **Hybrid compilation:** Extract structural dependencies deterministically, then use Savant's global catalog context to propose semantic relationships with provenance, transformations, certainty and supporting evidence.
3. **Persistent semantic graph (`graph.py`):** Store relationships independently of any individual workflow, distinguishing deterministic, confirmed, inferred and uncertain edges.
4. **Dependency-aware planning (`planner.py`):** Interpret user objectives into confirmable contracts, construct relevant subgraphs, resolve required inputs and order operations according to prerequisites.
5. **Contract sandbox (`sandbox.py`):** Simulate the workflow against its objective contract, required inputs, fictional authorization and dependency constraints, returning explicit `COMPLETED_OBJECTIVE`, `INCOMPLETE_PLAN` or `BLOCKED_PLAN` states.

---

## Quickstart

Action Atlas supports a recorded and offline demonstration without a Savant API key.

Requirements: Python 3.11 or newer (standard library only; no `pip install` required).

```bash
git clone https://github.com/n1shanthb/action-atlas.git
cd action-atlas
python action_atlas/server.py 8765
```

Open: `http://127.0.0.1:8765`

The application loads the persisted global graph (`atlas_global_1m`, `2,376` tools, `4,466` edges) and exposes Atlas Explorer, Workflow Studio, Semantic Laboratory and Benchmark Lab.

### Recommended walkthrough

1. Open the **Semantic Laboratory** (`#semantic`).
2. Run the **S2** queue-identifier experiment (`ranking_bonus=0.0`).
3. Inspect the semantic relationship between `sid` and `QueueSid`.
4. Compare the enabled, removed and restored relationship configurations.
5. Explore the complete 2,376-tool catalog in **Atlas Explorer** and **Catalog**.
6. Create and confirm a workflow contract in **Workflow Studio**.
7. Review the measured results in **Benchmark Lab**.

### Optional live Savant integration

Supply your own `SUBQ_API_KEY` through **Settings** in the top bar (kept in browser memory) or `.env` (excluded from git). Live inference may incur provider charges; recorded demonstrations and local simulation require no live credentials.

---

## Reproducibility

Run the automated regression suite (no API key required):

```bash
python -m unittest discover -s action_atlas -v
```

All **26 tests** pass offline (`Ran 26 tests in 5.83s`).

Recorded provider artifacts, graph artifacts, benchmark outputs and scoring utilities are included to support independent inspection. For full experimental logs, per-trial breakdowns, and epistemic boundaries, read **[ACTION_ATLAS_REPORT.md](ACTION_ATLAS_REPORT.md)**.

---

## Execution Model & Scope

- **Pre-execution workflow verification:** Action Atlas uses a stateful contract sandbox to validate dependency ordering, parameter propagation, prerequisites and objective completion without triggering external side effects. Provider-specific behavior and live authorization remain outside the current verification scope.
- **Credential-free evaluation:** The application runs locally, allowing developers and evaluators to explore compiled graphs and reproduce workflow simulations without third-party credentials or additional inference costs.
- **Incremental semantic compilation:** The global catalog indexes 2,376 tools across six ecosystems. The compiled graph contains 4,466 relationships connecting 515 tools. Its extensible architecture supports additional semantic refinement passes and custom catalog ingestion.
---

## Licensing & Attribution

- Original Action Atlas source code (`action_atlas/`, original scripts in `benchmark/action_atlas*/`) is licensed under the MIT License ([LICENSE](LICENSE)).
- Third-party OpenAPI specs and benchmark corpora remain subject to their upstream terms; see [NOTICE.md](NOTICE.md).

---

## Built with Savant

Action Atlas demonstrates a different use of long-context inference:

**Compile reusable knowledge instead of repeatedly generating disposable answers.**

Compile once. Resolve repeatedly.

Built for the Subquadratic Contextmaxxing Competition.
