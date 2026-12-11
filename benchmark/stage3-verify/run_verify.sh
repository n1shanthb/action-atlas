#!/usr/bin/env bash
set -euo pipefail
cd ~/rollout-replay
BASE=$PWD
export PATH="$BASE/go/bin:$PATH" GOMODCACHE="$BASE/cache/mod" GOCACHE="$BASE/cache/build" GOPATH="$BASE/cache/gopath" GOTOOLCHAIN=local GOPROXY=off
PG=/usr/lib/postgresql/18/bin
"$PG/pg_ctl" -D "$BASE/db" -l "$BASE/logs/postgres.log" -o "-c unix_socket_directories='' -c listen_addresses=127.0.0.1 -p 6458" -w start
trap '"$PG/pg_ctl" -D "$BASE/db" -w stop >/dev/null || true' EXIT
export PGROLL_LOCAL_TEST_DSN="postgres://postgres@127.0.0.1:6458/postgres?sslmode=disable"

cp /mnt/e/avent/benchmark/stage3-verify/verify_candidates_test.go red/pkg/migrations/verify_candidates_test.go
# Remove our earlier stage1 patch if still present, or restore original op_set_check.go
if [ -f /tmp/op_set_check.go.orig ]; then
  cp /tmp/op_set_check.go.orig red/pkg/migrations/op_set_check.go
fi
rc=0
(cd red && go test -overlay="$BASE/red-overlay.json" -count=1 -v -run '^TestVerifyDiscoveredDefects$' ./pkg/migrations) > /mnt/e/avent/benchmark/stage3-verify/verify.log 2>&1 || rc=$?
echo "$rc" > /mnt/e/avent/benchmark/stage3-verify/verify.exit
cat /mnt/e/avent/benchmark/stage3-verify/verify.log
echo "VERIFY_EXIT=$rc"
