# Action Atlas — Competition Submission Assets (Draft, Not Published)

## 1. Public Repository Release Checklist
- [ ] Owner reviews third-party OpenAPI/catalog redistribution terms in `NOTICE.md`.
- [ ] Push final `main` commit to `origin/main` (`git push origin main`).
- [ ] Switch `https://github.com/n1shanthb/action-atlas` from **Private** to **Public** (only after owner approval).
- [ ] Verify `.env` is excluded (`git status` clean, zero secrets in `git log`).
- [ ] Record 90–120s demo video and upload to X post.
- [ ] Post on X tagging `@subquadratic`, `#BuiltWithSavant`, `#contest`, with GitHub repo link.
- [ ] Submit official competition entry form before **December 15, 2026, 11:59 PM PT (December 16, 2026, 1:29 PM IST)**.

---

## 2. 90–120 Second Demo Recording Script
- **0:00–0:20 (Landing & Problem):** Open `#landing`. Explain why agents fail across 2,376 tools (renamed IDs, hidden prerequisites, bare-ID collisions) and how Action Atlas compiles a persistent `ActionGraph` once with Savant (`1,186,006` tokens) and reuses it locally.
- **0:20–0:45 (Global Atlas Explorer):** Open `#atlas`. Show the 6 service clusters (`github`, `stripe`, `pagerduty`, `twilio`, `slack`, `jira`), click `twilio`, search `TWILIO_CREATEQUEUE`, and inspect `:sid -> QueueSid` evidence.
- **0:45–1:15 (Signature S2 Causal Proof):** Open `#semantic`. Click **1. Run S2 (Enabled, bonus=0)** → `COMPLETED_OBJECTIVE (2/2)`. Click **2. Remove :sid -> QueueSid & Rerun** → `BLOCKED_PLAN` (`QueueSid` unresolved). Click **3. Restore Edge & Rerun** → `COMPLETED_OBJECTIVE`.
- **1:15–1:45 (Workflow Studio & Contract Confirmation):** Open `#studio`. Enter a multi-service objective, click **1. Interpret Contract**, show `user_confirmed_intent` milestones, click **Confirm Contract & Simulate →** → `COMPLETED_OBJECTIVE`, and show the node-based DAG + Parameter Binding Inspector.
- **1:45–2:00 (Benchmark Lab & Close):** Open `#benchmark`. Highlight the Flagship `obj1` exact vs. `EQUIVALENCE_REGISTRY_V1` breakdown and 5-arm ablation. End on `"26/26 tests passing, zero live mutations, ready to run locally with no API key."`

---

## 3. X (Twitter) Announcement Draft
> Built **Action Atlas** for the @subquadratic Contextmaxxing `#contest` (`#BuiltWithSavant`) — a semantic action dependency compiler targeting **Best Agent Workflow**.
>
> Instead of re-prompting 2,376 API/MCP tools on every task, Action Atlas uses `subq-savant-1.4` (`1.19M` tokens) once to compile a typed `ActionGraph` (4,466 edges across GitHub, Stripe, PagerDuty, Twilio, Slack, Jira), then runs deterministic contract confirmation + symbolic sandbox simulation locally at 0 tokens.
>
> Reproducible causal proof (`S2`, `ranking_bonus=0`): removing a single Savant-discovered renamed-ID edge (`:sid -> QueueSid`) drops Twilio queue listing from `COMPLETED_OBJECTIVE` to `BLOCKED_PLAN`.
>
> Repo (26/26 tests, runs offline with no API key): https://github.com/n1shanthb/action-atlas

---

## 4. Official Submission Form Answers (Draft)
- **Project Name:** Action Atlas
- **Category:** Best Agent Workflow
- **Short Description:** A universal semantic action dependency compiler that turns OpenAPI, MCP, and multi-service tool catalogs (2,376 tools across 6 ecosystems) into a typed, evidence-backed `ActionGraph` for contract-confirmed workflow synthesis and zero-mutation sandbox simulation.
- **How Savant is Used:** `subq-savant-1.4` compiles the uncompressed 2,376-tool catalog (`1,186,006` input tokens, `197.13s`) to discover renamed-identifier mappings, conditional prerequisites, and verification links (`53` Savant edges merged with `4,413` deterministic schema edges), and powers optional live compact goal resolution (`~10K–12.4K` tokens).
- **Key Benchmark Summary:** On a 5-arm causal ablation (`S1`–`S3`), deterministic graphs (`det_v1` `4,413` edges; `det_v2` `33,540` nested edges) score `0/3`, whereas `atlas_global_1m` scores `3/3` (and `S2` `:sid -> QueueSid` still passes with `ranking_bonus=0.0`). On Flagship `obj1`, repaired simulation achieves `20/20` simulated steps and `8/8` milestones (`INCOMPLETE_PLAN` `6/8` on exact IDs; `COMPLETED_OBJECTIVE` `8/8` under `EQUIVALENCE_REGISTRY_V1`).
- **Known Limitations:** Symbolic contract simulation only (no live third-party HTTP mutations); `35/53` strict vs. `42/53` audit grounding on Savant edges (`16/18` Jira/GitHub edges marked `inferred_requires_confirmation`); local single-user HTTP server.
