#!/usr/bin/env bash
# Run only in a clean, disposable Linux amd64 build environment.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
export GOENV=off GOWORK=off GOTOOLCHAIN=local CGO_ENABLED=0
export GOOS=linux GOARCH=amd64 GOAMD64=v1 GOFLAGS=-buildvcs=false
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/tests"
test "$(go env GOVERSION)" = go1.26.5
mkdir caddy-build
cd caddy-build
for dir in first second; do
    mkdir "$dir"
    (
        cd "$dir"
        export GOCACHE="$PWD-cache" GOMODCACHE="$PWD-modules"
        python3 -c 'from caddy_l4 import build; build()'
        head -n 3 "$root/config/caddy-l4.sha256" | sha256sum --strict -c -
        go version -m caddy > versions.txt
        grep -F $'dep\tgithub.com/caddyserver/caddy/v2\tv2.11.4\t' versions.txt
        grep -F $'dep\tgithub.com/mholt/caddy-l4\tv0.1.2\t' versions.txt
        ./caddy list-modules | sort > modules.txt
        for module in layer4 layer4.matchers.tls layer4.handlers.proxy layer4.handlers.close \
            tls.handshake_match.sni http.handlers.reverse_proxy; do
            grep -Fx "$module" modules.txt
        done
        sha256sum caddy go.mod go.sum modules.txt > SHA256SUMS
        cat SHA256SUMS
        cmp SHA256SUMS "$root/config/caddy-l4.sha256"
    )
done
for file in caddy go.mod go.sum modules.txt; do
    cmp "first/$file" "second/$file"
done
cd first
sha256sum -c SHA256SUMS
python3 -c 'import asyncio, caddy_l4; asyncio.run(asyncio.wait_for(caddy_l4.test(), 20))'
