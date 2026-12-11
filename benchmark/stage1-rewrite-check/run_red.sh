#!/usr/bin/env bash
set -euo pipefail
cd ~/rollout-replay
BASE=$PWD
export PATH="$BASE/go/bin:$PATH" GOMODCACHE="$BASE/cache/mod" GOCACHE="$BASE/cache/build" GOPATH="$BASE/cache/gopath" GOTOOLCHAIN=local GOPROXY=off
PG=/usr/lib/postgresql/18/bin
"$PG/pg_ctl" -D "$BASE/db" -l "$BASE/logs/postgres.log" -o "-c unix_socket_directories='' -c listen_addresses=127.0.0.1 -p 6458" -w start
trap '"$PG/pg_ctl" -D "$BASE/db" -w stop >/dev/null || true' EXIT
export PGROLL_LOCAL_TEST_DSN="postgres://postgres@127.0.0.1:6458/postgres?sslmode=disable"
cp /mnt/e/avent/benchmark/stage1-rewrite-check/rewrite_check_regression_test.go red/pkg/migrations/rewrite_check_regression_test.go
rc=0
(cd red && go test -overlay="$BASE/red-overlay.json" -count=1 -v -run '^TestRewriteCheckExpressionSubstringRegression$' ./pkg/migrations) > /mnt/e/avent/benchmark/stage1-rewrite-check/red.log 2>&1 || rc=$?
echo "$rc" > /mnt/e/avent/benchmark/stage1-rewrite-check/red.exit
cat /mnt/e/avent/benchmark/stage1-rewrite-check/red.log
echo "RED_EXIT=$rc"
