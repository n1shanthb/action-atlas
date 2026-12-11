# Contextmaxxing benchmark handoff

**Resume at the Rollout Witness oracle-evidence control.** Do not rerun the completed smoke test or prior-art research. No scored full-context versus retrieval pair exists. Keep Context Merge Queue secondary. Neither project was rejected. This is an isolated public-source benchmark, not a change to an existing repository.

## What is here

| Path (under benchmark/) | Contents |
|---|---|
| pgroll/ | Authentic pre-fix pgroll snapshot c560500, including the exact upstream Go regression fixture. Do not send Go tests or fixed revision to the model. |
| rollout/ | Independent PG17 red/green execution scripts, tutorial fixtures, preserved raw logs and exit codes, pinned archive hashes, synthetic calibration, and evidence checker. |
| merge/ | ANTLR and RestyGWT pinned Java fixtures and reduced executable oracles, synthetic controls, logs, and original nested bundle with extra raw logs. Pins and scope are in the result JSON and upstream metadata. |
| runner/ | Existing BM25/context-pack code, structural scorer, deterministic comparator, tests, and mocks. |
| prompts/, oracle/, *-case.json, *-oracle.json | Shared live task, arm-specific pack definitions, curated pre-fix oracle evidence, original case selectors and evaluator-only ground truth. |
| stream-results/ | Portable Savant Responses SSE transport and preserved original smoke metrics/output. |
| results/, sequential/, reports/ | Historical pilot failures, rerun HTTP/usage/timing logs and adjudication, earlier Word report. |
| legacy/ | Prior transport/rerun source for provenance. Local key-loading was replaced with an environment lookup during export. Do not run these scripts to resume. |
| resume_rollout.py | New portable one-request checkpointed wrapper; no API use during handoff. |

## Preserved results (not new measurements)

* **Native pgroll regression:** the identical upstream test failed on c560500 and passed on 5572955 with PostgreSQL 17.12 and Go 1.24.4. Fixture SHA-256: 7a37e4a68b23f20221a03806fd2c98386d191a389c54ab92488c6ff8ea6e90f7. The harness substitutes native loopback PostgreSQL for Docker bootstrapping. Failure was a quoted mixed-case table name resolving incorrectly in the backfill row-count fallback. Ground truth and scope: rollout/rollout_evidence.json, rollout/logs/{red,green}.log.
* **Separate mixed-client tutorial:** early completion left the new client healthy but broke the old client with SQLSTATE 42P01; waiting and rollback controls behaved as expected. This was a deliberately modified schedule using authentic upstream tutorial migrations, not a second historical bug.
* **Initial API pilot:** results/rollout-full-65536.json is the preserved completed ~19.9K-input response (NO_EVIDENCE). Other pilot arms did not yield a comparable final answer; use the .status files, not inferred reasons.
* **Sequential rerun:** full context timed out at 157.698 s. Retrieval got a first response at 99.448 s and used all 17,000 completion tokens on reasoning at follow-up (158.091 s; length stop). Neither was scored. See sequential/requests.json.
* **Streaming known-answer:** HTTP 200, first answer token 10.242 s, total 10.289 s, 39 reasoning tokens, completed, correct JSON. See stream-results/smoke.json. The runtime then stopped before any rollout-tier request. A later resumed turn stopped before it sent the oracle call. No reason was provided for those stops; they are not recorded as provider failures or quota exhaustion. Both temporary keys were revoked.

## Layout and prerequisites

Unzip into a fresh local directory. On Windows use WSL2 (prefer a Debian 13 / x86-64 distro for the exact PostgreSQL binary replay) and extract into its Linux filesystem, not an existing checkout. Bash commands below assume the current directory is this ZIP's extracted root. Python 3.10+ (stdlib only) runs prompt packing, scoring, SSE, and portable SQLite checks. Use Python 3.12 for parity. Git and a JDK with both java and javac are needed only for optional Java/Git oracle reruns. The native pgroll replay additionally requires Linux x86-64, curl, tar, sha256sum, dpkg-deb, native PostgreSQL runtime libraries, and two free loopback ports (6458 and 6459). The setup script fetches pinned Go and PostgreSQL; it does not install system packages. If ldd identifies missing libraries, install them in the WSL distro using its normal package manager. Do not change existing repositories.

From the extracted root, verify hashes (verified for the handoff archive; do not overwrite this copy's raw logs):

    sha256sum -c SHA256SUMS
    cd benchmark

Optional **prompt preparation only**, no API and no benchmark execution:

    python3 resume_rollout.py --arm oracle --run-id oracle-preview
    python3 resume_rollout.py --arm full --tier 1 --run-id full20-preview
    python3 resume_rollout.py --arm retrieval --tier 1 --run-id retrieval20-preview

## Resume commands (local Codex, only if the user still authorizes live runs)

Verify current account-specific $0 input and output for the exact model and endpoint. The prior promotional pricing is historical and does not authorize a paid fallback. Obtain a temporary local key through the user's approved flow. Set it only in the local shell with hidden input; do not paste it into Codex or this package. Keep its lifecycle scoped to this benchmark. Create free-window-local.json using the following shape, with freshly verified UTC timestamps and a true attestation **only if actually verified**:

    {"model":"subq-savant-1.4","endpoint":"https://api.subq.ai/v1/responses","verified_at_utc":"ACTUAL-UTC-ISO8601","free_until_utc":"ACTUAL-UTC-ISO8601","confirmed_no_charge_for_account":true}

Use a short, verified validity horizon if the promotion's exact expiry is unpublished; do not infer free access from the submission deadline. In Bash:

    read -rsp 'Local SubQ key: ' SUBQ_API_KEY; echo
    export SUBQ_API_KEY
    python3 resume_rollout.py --arm oracle --run-id oracle-01 --live-verified-free free-window-local.json
    python3 resume_rollout.py --arm full --tier 1 --run-id full20-01 --live-verified-free free-window-local.json
    python3 resume_rollout.py --arm retrieval --tier 1 --run-id retrieval20-01 --live-verified-free free-window-local.json
    unset SUBQ_API_KEY

Revoke the temporary key through the SubQ console when no longer required. Stop if free access cannot be verified or the provider reports an auth, credit or rate restriction. Do not add credit. The script makes one streaming request per invocation, without retries or redirects. A hard per-call deadline and read timeout are separate. Save each prompt, input manifest, final output/partial status, HTTP and request IDs when available, first-answer timing, provider reasoning counts, finish reason and structural score. Reasoning-onset event time is not necessarily the first reasoning token; if encrypted, that time is unavailable. Preserve failures by using a new run ID for retries. Only resume missing arms.

The commands above use one-pass retrieval. For the stronger adaptive arm, use --reserve-followup on its first invocation and, if a second call is justified, add --followup local-runs/RETRIEVAL-ID.json on a new retrieval invocation. Keep its full and first retrieval verdicts as well. Report all calls and actual token counts. Keep the same decoding settings between arms. Treat provider-reported tokens, not bytes, as the x-axis. Only after the first matched test is scorable, try --tier 2, 3, 4, 5 as authentic coverage allows. Stop at corpus saturation rather than padding. Changing the corpus definition requires a new, paired run. A single shared success is a tie on this fixture, not proof of a model advantage.

## Scoring and independent execution

A completed answer is only a candidate. Require valid citations in presented source and a concrete executable sequence. The structural scorer only checks verdict/coverage, not behavior. Record a separate behavioral result per arm: verified failure, refuted, not executable, or not run. Never treat NO_EVIDENCE, transport failure, or reasoning exhaustion as proof of safety. Do not execute raw model text or run against real databases. Translate only relevant, reviewed steps into a disposable fixture. If a proposed sequence matches the included regression's preconditions and operation, replay that exact pinned test; for a materially different sequence write a separate local test, record the translation, and verify a negative control. Do not award a behavioral pass from a prose match.

For the pre-existing independent native checks, use a **copy** so historical logs remain intact. From benchmark/:

    cp -a rollout rollout-replay
    bash rollout-replay/setup_pinned_linux.sh
    bash rollout-replay/run_pgroll_pair.sh
    grep -q 'relation "users" does not exist' rollout-replay/logs/red.log
    test "$(cat rollout-replay/logs/red.exit)" = 1
    test "$(cat rollout-replay/logs/green.exit)" = 0
    bash rollout-replay/run_pgroll_docs_fixture.sh

For optional reduced merge review from benchmark/, use a copy as these scripts write fresh results:

    cp -a merge merge-replay
    (cd merge-replay && python3 authentic.py && python3 restygwt.py && python3 calibrate.py && python3 -m unittest -v)

## Missing, excluded, and not measured

* **Excluded on purpose:** keys, encrypted key blobs, private key files, credentials, shell/browser state, and credential transport material. The prior transient private handoffs were removed or expired. No completed result depends on recovering a key.
* **Not recoverable here:** the initial failure details beyond the preserved generic .status entries; the sequential retrieval first-response text and search terms (request timing and usage survive); any provider-side output after the original full-context client timeout. No raw bodies were invented. The previous turns did not submit a streaming rollout oracle or matched tier, so no such files exist.
* **Regenerable, not bundled:** downloaded toolchain/PG archives, unpacked fixed checkout, Go module/build cache, scratch databases, binaries, and generated local Docker-bootstrap overlay. The exact URLs/hashes and generator are provided. The pinned pre-fix tree and exact regression fixture are bundled. The oracle pack and portable wrapper were prepared for this handoff, not measured in a live run.
* The handoff checked archive integrity and offline prompt construction only. It did not call Savant, create a key, rerun the smoke/calibrations or claim new benchmark measurements.
