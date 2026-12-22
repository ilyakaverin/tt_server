#!/bin/bash
# CI only. No host listeners, service manager, public CA or production files.
set -euo pipefail
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
root="$PWD/caddy-build"
(
    cd "$root/first"
    sha256sum --strict -c "$PYTHONPATH/config/caddy-l4.sha256"
    GOCACHE="$root/first-cache" GOMODCACHE="$root/first-modules" CGO_ENABLED=0 \
        GOTOOLCHAIN=local go build -mod=readonly -trimpath -o ../stock github.com/caddyserver/caddy/v2/cmd/caddy
)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp "$root/stock" "$work/caddy"
cp "$root/first/caddy" "$work/l4"
cp templates/caddy-http01.caddy "$work/"
cd "$work"
export HOME="$work" XDG_CONFIG_HOME="$work/config" XDG_DATA_HOME="$work/data"
export ACME_EMAIL=admin@example.test TPROXY_HOSTNAME=relay.test TT_VPN_HOSTNAME=vpn.test
python3 -m lib.caddy_routes > candidate
cat > rehearse <<'INNER'
set -euo pipefail
export HOME="$PWD" XDG_CONFIG_HOME="$PWD/config" XDG_DATA_HOME="$PWD/data"
export ACME_EMAIL=admin@example.test
./l4 validate --adapter caddyfile --config candidate
echo "PASS: unmodified candidate validated"
for name in relay vpn; do
    openssl req -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
        -days 1 -subj "/CN=$name.test" -addext "subjectAltName=DNS:$name.test" \
        -keyout "$name.key" -out "$name.pem"
done
cat > Caddyfile <<'EOF'
{
    admin off
    servers {
        protocols h1 h2
    }
}
https://relay.test {
    tls relay.pem relay.key
    reverse_proxy 127.0.0.1:8080
}
EOF
mkdir -m 700 saved
cp -p caddy Caddyfile saved/
sha256sum caddy Caddyfile > saved/SHA256SUMS
./caddy list-modules > stock.modules
if grep -Fx layer4 stock.modules; then exit 1; fi
if ./caddy validate --config candidate --adapter caddyfile >/dev/null 2>&1; then exit 1; fi
python3 -u - <<'PY' &
from http.server import BaseHTTPRequestHandler, HTTPServer
class Echo(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.headers.get("X-Forwarded-For", "").encode())
HTTPServer(("127.0.0.1", 8080), Echo).serve_forever()
PY
openssl s_server -accept 127.0.0.1:8443 -cert vpn.pem -key vpn.key -www > vpn.log 2>&1 &
start_front() {
    ./caddy validate --config Caddyfile
    ./caddy run --config Caddyfile > front.log 2>&1 &
    pid=$!
    for i in {1..50}; do
        kill -0 "$pid" || break
        if result=$(curl --noproxy '*' --interface 127.0.0.2 --resolve relay.test:443:127.0.0.1 \
            --cacert relay.pem --max-time 2 -fsS https://relay.test/); then
            [[ "$result" == 127.0.0.2 ]] || { echo "unexpected relay peer: $result"; exit 1; }
            return 0
        fi
        sleep .1
    done
    cat front.log
    return 1
}
stop_front() {
    kill -TERM "$pid"
    wait "$pid"
}
start_front
stop_front
mv l4 caddy
sed '/^https:\/\/relay.test:8444 {/a\    tls relay.pem relay.key' candidate > Caddyfile
start_front
curl --noproxy '*' --resolve vpn.test:443:127.0.0.1 --cacert vpn.pem \
    --max-time 4 -fsS https://vpn.test/ > vpn.response
grep -q 's_server' vpn.response
echo "PASS: relay source address and VPN TLS through one Caddy"
stop_front
cp -p saved/caddy saved/Caddyfile .
sha256sum -c saved/SHA256SUMS
start_front
if ss -H -ltn 'sport = :8444' | grep -q .; then exit 1; fi
stop_front
echo "PASS: stock binary and configuration restored, relay HTTPS recovered"
INNER
sudo unshare --net --pid --fork --kill-child bash -seu -- "$(id -u)" "$(id -g)" <<'NS'
ip link set lo up
sysctl -qw net.ipv4.ip_unprivileged_port_start=0
exec setpriv --reuid="$1" --regid="$2" --clear-groups bash ./rehearse
NS
