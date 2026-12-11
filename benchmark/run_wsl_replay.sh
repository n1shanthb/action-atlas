#!/usr/bin/env bash
set -euo pipefail
cd ~/rollout-replay
python3 - <<'PY'
from pathlib import Path
p = Path('run_pgroll_pair.sh')
s = p.read_text()
s = s.replace('$BASE/pg/usr/lib/postgresql/17/bin', '/usr/lib/postgresql/18/bin')
s = s.replace('$BASE/pg/usr/share/postgresql/17', '/usr/share/postgresql/18')
s = s.replace('POSTGRES_VERSION=17.12', 'POSTGRES_VERSION=18.7')
p.write_text(s)
PY
bash run_pgroll_pair.sh
echo "RED_EXIT=$(cat logs/red.exit)"
echo "GREEN_EXIT=$(cat logs/green.exit)"
