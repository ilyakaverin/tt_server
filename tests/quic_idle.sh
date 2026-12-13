#!/bin/bash
# Real HTTP/3 control, or an isolated reproduction on a disposable VM.
set -euo pipefail
cd "$(dirname "$0")/.."
archive=$(realpath "${1:?pass the pinned Linux x86_64 release archive}")
mode=${2:-control}
curl -q -V | grep -qw HTTP3 || { echo 'curl with HTTP3 required' >&2; exit 1; }
case "$mode" in
    control) [[ $EUID != 0 ]] || { echo 'Run control without root' >&2; exit 1; } ;;
    kernel) [[ $EUID == 0 ]] || { echo 'Kernel test needs a disposable VM and root' >&2; exit 1; } ;;
    *) exit 2 ;;
esac
umask 077
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp "$archive" "$work/release.tar.gz"
hash=$(awk '$2=="trusttunnel-v1.3.1-linux-x86_64.tar.gz" {print $1}' config/trusttunnel.sha256)
[[ $hash =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$hash" "$work/release.tar.gz" | sha256sum -c -
tar -xzf "$work/release.tar.gz" --strip-components=1 -C "$work" trusttunnel-v1.3.1-linux-x86_64/trusttunnel_endpoint
rm "$work/release.tar.gz"
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost \
    -addext subjectAltName=DNS:localhost -out "$work/cert.pem" -keyout "$work/key.pem" 2>/dev/null
printf '[[client]]\nusername="fixture"\npassword="%s"\n' "$(openssl rand -hex 20)" >"$work/credentials.toml"
touch "$work/rules.toml"
cat >"$work/hosts.toml" <<'EOF'
[[main_hosts]]
hostname="localhost"
cert_chain_path="cert.pem"
private_key_path="key.pem"
EOF
addr=127.0.0.1
if [[ $mode == kernel ]]; then
    addr=192.0.2.1
    echo '192.0.2.2/32' >"$work/ipv4.txt"
    echo '2001:db8::2/128' >"$work/ipv6.txt"
    python3 -m lib.nft_filter "$work" --uid 65534 --interface veth0 --address "$addr" --port 18443 >"$work/filter.nft"
fi
cat >"$work/vpn.toml" <<EOF
listen_address="$addr:18443"
credentials_file="credentials.toml"
rules_file="rules.toml"
[listen_protocols.http1]
[listen_protocols.http2]
[listen_protocols.quic]
[reverse_proxy]
server_address="127.0.0.1:18444"
path_mask="/"
h3_backward_compatibility=false
EOF
cat >"$work/origin.py" <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
import time

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        delay = int(self.path[1:])
        time.sleep(delay)
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")
        print("sent", delay, flush=True)

HTTPServer(("127.0.0.1", 18444), Handler).serve_forever()
PY
runner=()
if [[ $mode == kernel ]]; then
    chown root:65534 "$work" "$work"/*.toml "$work"/*.pem "$work/trusttunnel_endpoint"
    chmod 750 "$work" "$work/trusttunnel_endpoint"
    chmod 640 "$work"/*.toml "$work"/*.pem
    runner=(unshare --net --)
fi
cd "$work"
"${runner[@]}" bash -s -- "$mode" "$addr" "$(readlink /proc/self/ns/net)" <<'SH'
set -euo pipefail
client=()
server=()
cleanup() {
    for pid in ${endpoint:-} ${origin:-} ${peer:-}; do
        kill "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    done
}
trap cleanup EXIT
if [[ $1 == kernel ]]; then
    [[ $(readlink /proc/self/ns/net) != "$3" ]]
    ip link set lo up
    ip link add veth0 type veth peer name veth1
    unshare --net -- sleep 90 &
    peer=$!
    for _ in {1..100}; do
        [[ $(readlink "/proc/$peer/ns/net") != $(readlink /proc/self/ns/net) ]] && break
        sleep .02
    done
    kill -0 "$peer"
    [[ $(readlink "/proc/$peer/ns/net") != $(readlink /proc/self/ns/net) ]]
    ip link set veth1 netns "$peer"
    client=(nsenter -t "$peer" -n)
    ip addr add 192.0.2.1/24 dev veth0
    ip link set veth0 up
    "${client[@]}" ip addr add 192.0.2.2/24 dev veth1
    "${client[@]}" ip link set veth1 up
    nft -f filter.nft
    for name in nf_conntrack_udp_timeout nf_conntrack_udp_timeout_stream; do
        echo 4 >"/proc/sys/net/netfilter/$name"
    done
    server=(setpriv --reuid=65534 --regid=65534 --clear-groups)
fi
python3 origin.py >sent.log 2>origin.log &
origin=$!
"${server[@]}" ./trusttunnel_endpoint vpn.toml hosts.toml --jobs 1 >endpoint.log 2>&1 &
endpoint=$!
for _ in {1..100}; do
    grep -q 'Listening to UDP' endpoint.log && break
    sleep .05
done
kill -0 "$endpoint" "$origin"
request() {
    "${client[@]}" curl -q --noproxy '*' --http3-only --resolve "localhost:18443:$2" \
        --cacert cert.pem --max-time 12 -fsS -w ' %{http_version}' "https://localhost:18443/$1"
}
[[ $(request 0 "$2") == 'ok 3' ]]
if [[ $1 == control ]]; then
    [[ $(request 8 "$2") == 'ok 3' ]]
    echo 'HTTP/3 control passed with an eight-second delayed response'
else
    drops() {
        nft -j list chain inet tt_filter vpn_egress | python3 -c '
import json,sys
rules = [x["rule"] for x in json.load(sys.stdin)["nftables"] if "rule" in x]
counts = [e["counter"]["packets"] for r in rules if "@blocked_v4" in str(r) for e in r["expr"] if "counter" in e]
assert len(counts) == 1
print(counts[0])'
    }
    before=$(drops)
    rc=0
    request 8 "$2" >/dev/null || rc=$?
    grep -qx 'sent 8' sent.log
    kill -0 "$endpoint"
    [[ $rc == 28 && $(drops) -gt $before ]]
    [[ $(request 0 "$2") == 'ok 3' ]]
    echo 'Reproduced delayed HTTP/3 loss with an IPv4 drop and successful fresh request'
fi
SH
