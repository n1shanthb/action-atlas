# Contextmaxxing offline lab runner

A disposable Python standard-library runner. It creates no repo state. It does not apply migrations, commit plans, execute checked-out code, or claim the witness is behaviorally true. Use a separate simulator/oracle for that.

## Input and output
Case JSON has only a task prompt and corpus selector:
- Git: {"prompt":"...", "corpus":{"repo":"/exact/local/public/repo","commit":"<40-hex commit>","prefixes":["src","docs"]}}
- Already pinned archive or synthetic fixture: {"prompt":"...", "corpus":{"root":"/exact/read-only/root","paths":["docs/example.md","src/example.py"]}}

Select paths by a predeclared label-blind rule. Exclude future commits, oracle/test files, local secrets and private IP. Files are not executed; their contents enter the prompt as explicitly untrusted source blocks. Blob/section digests make the pack inspectable. Git reads exact commit blobs instead of mutable worktree data.

Keep oracle JSON separate: {"expected":"CONFLICT","evidence_prefixes":["src/"],"evidence_ranges":[{"path":"src/example.py","start":4,"end":6}],"witness":["step_a","step_b"]}. Keys are optional. Path prefixes and ranges are structural scoring; semantics and simulated behavior require the separate oracle.

Run any arm:
    python3 runner.py case.json --oracle oracle.json --arm deterministic --budget 65536 --universe 1048576 --tiers 65536 262144 1048576
    python3 runner.py case.json --oracle oracle.json --arm retrieval --budget 65536 --universe 1048576 --tiers 65536 262144 1048576 --mock replies.json
    python3 runner.py case.json --oracle oracle.json --arm full --budget 1048576 --universe 1048576 --tiers 65536 262144 1048576 --mock replies.json

Replies are an array of response objects, each with verdict, evidence path/start/end, witness, and optionally search phrases. The retrieval arm uses BM25, compound symbol/path splitting, exact matches and bounded adjacency, then up to four model-proposed queries in a second round. The full arm takes a deterministic prefix. Both are restricted to the same declared universe; retrieval is free to search the entire universe before packing. A response may cite only presented line ranges. The deterministic arm produces ranked citations and NO_EVIDENCE; it does not make a domain-specific decision, so use the authored simulator as a stronger decision comparator where available.

Budgets in this version are rendered UTF-8 bytes (not actual provider tokens); use provider usage for any real result. Nested tiers may saturate before target size, which coverage makes explicit. Mock results are transport verification, not Savant results.

## Network guard
No network by default. The OpenCode free model returned HTTP 429 on the parent’s smoke test; this runner did not retry it or invoke a provider. The optional direct endpoint requires independently verified account-specific free access, fresh expiry evidence, explicit flag and SUBQ_API_KEY. It refuses fallback, redirects, and retry. Do not use a real key unless free access is independently confirmed. This runner does not implement OpenCode CLI transport.

The live cap defaults to 17,000 completion tokens, including model reasoning, and can be set with --max-tokens from 1 to 20,000. A length stop, empty/null output or malformed JSON is an explicit failed result with no score and no retry. Local Python uses the standard environment/system proxy configuration; redirects are not followed.

Set SUBQ_API_KEY **only in your local terminal environment**. In Bash: run read -rsp 'SubQ API key: ' SUBQ_API_KEY, then export SUBQ_API_KEY. The read keeps typing hidden. Never post the key in chat or add it to a tracked file. Unset it after finishing with unset SUBQ_API_KEY.

The explicit --live-verified-free manifest is evaluator-local JSON with:
- source: https://subq.ai/contextmax or https://console.subq.ai/
- endpoint: https://api.subq.ai/v1/chat/completions
- model: subq-savant-1.4
- verified_at_utc and free_until_utc: actual verified ISO 8601 UTC instants. Verification must be no more than two hours old.
- confirmed_no_charge_for_account: true only after account-specific confirmation, not just promotional wording or an API key.
- max_calls: 1 or 2. A refused or timed-out attempt is not retried.

Offline acceptance: run PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_runner. Then run the deterministic and mock invocations above. Require deterministic_no_model or offline_mock_not_model_results, valid cited ranges, and consistent corpus prefix digests. These do not imply the live model passed.
