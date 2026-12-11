# Contextmaxxing Witness Benchmarks
This is a disposable offline research bundle, not a shipped product. No model comparison has run.
- Rollout: see rollout/rollout_evidence.json and rollout/logs. The verified native pair requires pinned Go and PostgreSQL dependencies listed in rollout/downloads/sha256.txt; binaries, dependencies and database directories are not bundled. The SQLite calibration runs with Python alone.
- Merge: see merge/summary.json and merge/README.md. The reduced Java oracles require Java and Git; the heterogeneous synthetic calibration runs with Python.
- Runner: from the bundle root, run:
  python runner/runner.py runner/merge-offline-case.json --oracle runner/merge-offline-oracle.json --arm retrieval --mock runner/merge-offline-mock.json
  python runner/runner.py runner/merge-offline-case.json --oracle runner/merge-offline-oracle.json --arm deterministic
The mock checks transport and evidence grading, not model performance. For an actual comparison, supply a qualified public snapshot and an independent executable oracle. Byte tiers are not model tokens.
Never paste an API key in chat or put it in the benchmark pack. See runner/README.md for terminal-only key entry and the account-specific verified-free precondition. If the console says requests are blocked, do not top up or run a paid endpoint. No secrets, private repository content or payment details are included.
