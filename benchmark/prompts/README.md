The shared prompt is rollout.txt; the exact JSON schema and context wrapper are in resume_rollout.py. For full context and retrieval, the invariant task and decoding controls are identical. Only the source blocks change.

* Oracle: curated original line spans in oracle/rollout-slices.json. No test, fixed code, prior failure text, or answer label is sent.
* Full: deterministic nested production-source selection beginning with migration entry, execution, schema, type-change, and backfill paths. Include all selected blocks in the tier.
* Retrieval: BM25 with path/symbol tokenization, three symptom-derived queries, and adjacent chunks from the same universe. Optionally reserve capacity for one follow-up with model-proposed searches. Persist both rounds and report their total token cost if used. A completed first verdict must not be discarded.
* Exact prompt text and source manifests are written locally as RUN-ID.prompt.txt and RUN-ID.inputs.json before every request. Provider-reported input tokens are the measured tier size; the byte budget is only a proxy.
