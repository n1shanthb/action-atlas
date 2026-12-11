#!/usr/bin/env bash
# Local Codex only; downloads public, pinned dependencies. Never calls a model API.
set -euo pipefail
cd "$(dirname "$0")"
[[ "$(uname -m)" == x86_64 ]] || { echo 'Use Linux x86_64 for the pinned binary archives'; exit 2; }
[[ "$(id -u)" != 0 ]] || { echo 'Run as a normal user (PostgreSQL initdb rejects root)'; exit 2; }
mkdir -p downloads go red green pg cache/{mod,build,gopath}
fetch() { [[ -s "downloads/$1" ]] || { curl --proto '=https' -fL --retry 2 "$2" -o "downloads/$1.partial"; mv "downloads/$1.partial" "downloads/$1"; }; }
fetch red.tar.gz https://codeload.github.com/xataio/pgroll/tar.gz/c560500
fetch green.tar.gz https://codeload.github.com/xataio/pgroll/tar.gz/5572955
fetch go.tar.gz https://go.dev/dl/go1.24.4.linux-amd64.tar.gz
fetch pg.deb https://deb.debian.org/debian/pool/main/p/postgresql-17/postgresql-17_17.12-0+deb13u1_amd64.deb
fetch pgclient.deb https://deb.debian.org/debian/pool/main/p/postgresql-17/postgresql-client-17_17.12-0+deb13u1_amd64.deb
sha256sum -c downloads/sha256.txt
tar --strip-components=1 -xzf downloads/go.tar.gz -C go
tar --strip-components=1 -xzf downloads/red.tar.gz -C red
tar --strip-components=1 -xzf downloads/green.tar.gz -C green
dpkg-deb -x downloads/pg.deb pg; dpkg-deb -x downloads/pgclient.deb pg
for arm in red green; do
  printf '7a37e4a68b23f20221a03806fd2c98386d191a389c54ab92488c6ff8ea6e90f7  %s/pkg/migrations/op_change_type_test.go\n' "$arm" | sha256sum -c -
done
export PATH="$PWD/go/bin:$PATH" GOMODCACHE="$PWD/cache/mod" GOCACHE="$PWD/cache/build" GOPATH="$PWD/cache/gopath" GOTOOLCHAIN=local
(cd red && go mod download)
(cd green && go mod download)
ldd pg/usr/lib/postgresql/17/bin/postgres | tee /dev/stderr | (! grep -q 'not found')
