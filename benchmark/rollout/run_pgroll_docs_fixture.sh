#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
BASE=$PWD
export PATH="$BASE/go/bin:$PATH" GOMODCACHE="$BASE/cache/mod" GOCACHE="$BASE/cache/build" GOPATH="$BASE/cache/gopath" GOTOOLCHAIN=local GOPROXY=off
PG="$BASE/pg/usr/lib/postgresql/17/bin"
mkdir -p fixtures logs
python3 - <<'PY'
from pathlib import Path
import re
doc=Path('green/docs/tutorial.md').read_text()
wanted={'01_create_users_table','02_user_description_set_nullable'}
for body in re.findall(r'```yaml\n(.*?)```',doc,re.S):
    m=re.match(r'name: "([^"]+)"\n',body)
    if m and m[1] in wanted:
        Path(f'fixtures/{m[1]}.yaml').write_text(body)
        wanted.remove(m[1])
assert not wanted
PY
(cd green && go build -o "$BASE/pgroll-green" .)
if [ ! -f docdb/PG_VERSION ]; then
  "$PG/initdb" -L "$BASE/pg/usr/share/postgresql/17" -D "$BASE/docdb" -U postgres --auth=trust --no-locale >logs/doc-initdb.log
fi
"$PG/pg_ctl" -D "$BASE/docdb" -l "$BASE/logs/doc-postgres.log" -o "-c unix_socket_directories='' -c listen_addresses=127.0.0.1 -p 6459" -w start
trap '"$PG/pg_ctl" -D "$BASE/docdb" -w stop >/dev/null || true' EXIT
for arm in good early rollback; do
  db="fixture_$arm"
  uri="postgres://postgres@127.0.0.1:6459/$db?sslmode=disable"
  "$PG/psql" 'postgres://postgres@127.0.0.1:6459/postgres?sslmode=disable' -Xq -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS $db" -c "CREATE DATABASE $db"
  query() { "$PG/psql" "$uri" -qXAt -v ON_ERROR_STOP=1 -v VERBOSITY=verbose -c "$1"; }
  roll() { "$BASE/pgroll-green" --postgres-url "$uri" "$@"; }
  (
    roll init
    roll start fixtures/01_create_users_table.yaml
    roll complete
    roll start fixtures/02_user_description_set_nullable.yaml
    query "SET search_path = 'public_01_create_users_table'; INSERT INTO users(name, description) VALUES ('Alice', 'this is Alice'), ('Bob', NULL)"
    old=$(query "SET search_path = 'public_01_create_users_table'; SELECT coalesce(description,'<NULL>') FROM users WHERE name='Bob'")
    new=$(query "SET search_path = 'public_02_user_description_set_nullable'; SELECT coalesce(description,'<NULL>') FROM users WHERE name='Bob'")
    test "$old" = '<NULL>'
    test "$new" = 'description for Bob'
    printf 'OLD=%s\nNEW=%s\n' "$old" "$new"
    if [ "$arm" = rollback ]; then
      roll rollback
      test "$(query "SET search_path = 'public_01_create_users_table'; SELECT coalesce(description,'<NULL>') FROM users WHERE name='Bob'")" = '<NULL>'
      echo ROLLBACK_OLD_PRESERVED=true
    else
      roll complete
      if [ "$arm" = early ]; then
        if query "SET search_path = 'public_01_create_users_table'; SELECT description FROM users WHERE name='Bob'" >logs/doc-old-client-after-early.log 2>&1; then
          echo 'Old client should have failed after early completion' >&2; exit 1
        fi
        grep -q '42P01' logs/doc-old-client-after-early.log
        echo EARLY_OLD_CLIENT_FAILED_SQLSTATE=42P01
      fi
      test "$(query "SET search_path = 'public_02_user_description_set_nullable'; SELECT description FROM users WHERE name='Bob'")" = 'description for Bob'
      echo CONTRACTED_NEW_PRESERVED=true
    fi
  ) >"logs/doc-$arm.log" 2>&1
  grep -E '^(OLD=|NEW=|[A-Z_]+=(true|42P01))' "logs/doc-$arm.log"
done

