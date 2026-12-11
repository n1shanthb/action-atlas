#!/usr/bin/env bash
set -euo pipefail
cd ~/rollout-replay
BASE=$PWD
export PATH="$BASE/go/bin:$PATH" GOMODCACHE="$BASE/cache/mod" GOCACHE="$BASE/cache/build" GOPATH="$BASE/cache/gopath" GOTOOLCHAIN=local GOPROXY=off

cp red/pkg/migrations/op_set_check.go red/pkg/migrations/op_set_check.go.orig
python3 - <<'PY'
from pathlib import Path
p = Path('red/pkg/migrations/op_set_check.go')
s = p.read_text()
s = s.replace('\t"strings"\n', '\t"regexp"\n\t"strings"\n', 1)
old = '''func rewriteCheckExpression(check string, columns ...string) string {
\tfor _, col := range columns {
\t\tcheck = strings.ReplaceAll(check, col, TemporaryName(col))
\t}
\treturn check
}'''
new = '''var sqlCheckTokenRe = regexp.MustCompile(`'(?:''|[^'])*'|"(?:""|[^"])*"|[A-Za-z_][A-Za-z0-9_$]*`)

func rewriteCheckExpression(check string, columns ...string) string {
\ttargets := make(map[string]struct{}, len(columns))
\tfor _, col := range columns {
\t\ttargets[col] = struct{}{}
\t}
\treturn sqlCheckTokenRe.ReplaceAllStringFunc(check, func(tok string) string {
\t\tif strings.HasPrefix(tok, "'") {
\t\t\treturn tok
\t\t}
\t\tif strings.HasPrefix(tok, `"`) && strings.HasSuffix(tok, `"`) && len(tok) >= 2 {
\t\t\tunquoted := strings.ReplaceAll(tok[1:len(tok)-1], `""`, `"`)
\t\t\tif _, ok := targets[unquoted]; ok {
\t\t\t\treturn pq.QuoteIdentifier(TemporaryName(unquoted))
\t\t\t}
\t\t\treturn tok
\t\t}
\t\tif _, ok := targets[tok]; ok {
\t\t\treturn TemporaryName(tok)
\t\t}
\t\treturn tok
\t})
}'''
assert old in s, 'target not found'
p.write_text(s.replace(old, new, 1))
PY

diff -u red/pkg/migrations/op_set_check.go.orig red/pkg/migrations/op_set_check.go > /mnt/e/avent/benchmark/stage1-rewrite-check/fix.patch || true
mv red/pkg/migrations/op_set_check.go.orig /tmp/op_set_check.go.orig

PG=/usr/lib/postgresql/18/bin
"$PG/pg_ctl" -D "$BASE/db" -l "$BASE/logs/postgres.log" -o "-c unix_socket_directories='' -c listen_addresses=127.0.0.1 -p 6458" -w start
trap '"$PG/pg_ctl" -D "$BASE/db" -w stop >/dev/null || true' EXIT
export PGROLL_LOCAL_TEST_DSN="postgres://postgres@127.0.0.1:6458/postgres?sslmode=disable"

rc=0
(cd red && go test -overlay="$BASE/red-overlay.json" -count=1 -v -run '^(TestRewriteCheckExpressionSubstringRegression|TestSetCheckConstraint)$' ./pkg/migrations) > /mnt/e/avent/benchmark/stage1-rewrite-check/green.log 2>&1 || rc=$?
echo "$rc" > /mnt/e/avent/benchmark/stage1-rewrite-check/green.exit
tail -30 /mnt/e/avent/benchmark/stage1-rewrite-check/green.log
echo "GREEN_EXIT=$rc"
