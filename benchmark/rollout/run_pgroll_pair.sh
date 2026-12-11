#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
BASE=$PWD
export PATH="$BASE/go/bin:$PATH" GOMODCACHE="$BASE/cache/mod" GOCACHE="$BASE/cache/build" GOPATH="$BASE/cache/gopath" GOTOOLCHAIN=local GOPROXY=off POSTGRES_VERSION=17.12
PG="$BASE/pg/usr/lib/postgresql/17/bin"
mkdir -p sock logs
chmod 700 sock
if [ ! -f db/PG_VERSION ]; then
  "$PG/initdb" -L "$BASE/pg/usr/share/postgresql/17" -D "$BASE/db" -U postgres --auth=trust --no-locale >logs/initdb.log
fi
"$PG/pg_ctl" -D "$BASE/db" -l "$BASE/logs/postgres.log" -o "-c unix_socket_directories='' -c listen_addresses=127.0.0.1 -p 6458" -w start
trap '"$PG/pg_ctl" -D "$BASE/db" -w stop >/dev/null || true' EXIT
export PGROLL_LOCAL_TEST_DSN="postgres://postgres@127.0.0.1:6458/postgres?sslmode=disable"
python3 - <<'PY'
from pathlib import Path
import json
root=Path.cwd()
source=root/'red/internal/testutils/util.go'
assert source.read_bytes()==(root/'green/internal/testutils/util.go').read_bytes()
s=source.read_text().replace(chr(9)+chr(34)+'time'+chr(34)+chr(10),'')
for value in ['github.com/testcontainers/testcontainers-go','github.com/testcontainers/testcontainers-go/modules/postgres','github.com/testcontainers/testcontainers-go/wait']:
  s=s.replace('\t"'+value+'"\n','')
start=s.index('func SharedTestMain')
end=s.index('// TestSchema',start)
s=s[:start]+'''// SharedTestMain connects to the same local disposable PostgreSQL for both arms.
func SharedTestMain(m *testing.M, postRunHooks ...func() error) {
    tConnStr = os.Getenv("PGROLL_LOCAL_TEST_DSN")
    if tConnStr == "" { log.Fatal("PGROLL_LOCAL_TEST_DSN missing") }
    db, err := sql.Open("postgres", tConnStr)
    if err != nil { log.Fatal(err) }
    if _, err = db.Exec("DO $$BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='pgroll') THEN CREATE ROLE pgroll; END IF; END$$"); err != nil { log.Fatal(err) }
    if err = db.Close(); err != nil { log.Fatal(err) }
    if code := m.Run(); code != 0 { os.Exit(code) }
    for _, hook := range postRunHooks { if err := hook(); err != nil { log.Fatal(err) } }
    os.Exit(0)
}

'''+s[end:]
replacement=root/'local_testutils_overlay.go'
replacement.write_text(s)
for arm in ['red','green']:
  original=root/arm/'internal/testutils/util.go'
  (root/f'{arm}-overlay.json').write_text(json.dumps({'Replace':{str(original):str(replacement)}}))
PY
for arm in red green; do
 rc=0
 (cd "$arm" && go test -overlay="$BASE/$arm-overlay.json" -count=1 -v -run '^TestChangeColumnType$/^can_change_the_type_of_a_column_on_a_table_with_a_case-sensitive_name$' ./pkg/migrations) > "logs/$arm.log" 2>&1 || rc=$?
 echo "$rc" >"logs/$arm.exit"
 tail -35 "logs/$arm.log"
done

