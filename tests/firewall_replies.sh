#!/bin/bash
# Run only in disposable network namespaces.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
printf '192.0.2.2/32\n' > "$work/ipv4.txt"
printf '2001:db8:1::2/128\n' > "$work/ipv6.txt"
python3 -m lib.nft_filter "$work" --uid 65534 --interface veth0 --address 192.0.2.1 --address 2001:db8:1::1 --port 18443 > "$work/filter.nft"
python3 -m lib.nft_emergency --uid 65534 > "$work/emergency.nft"
unshare --net -- bash -s -- "$work" <<'SH'
set -euo pipefail
ip link set lo up
ip link add veth0 type veth peer name veth1
unshare --net -- sleep 300 &
peer=$!
trap 'kill "$peer" 2>/dev/null || true; wait "$peer" 2>/dev/null || true' EXIT
for i in $(seq 1 100); do
    if [ "$(readlink /proc/self/ns/net)" != "$(readlink /proc/$peer/ns/net)" ]; then break; fi
    sleep .05
done
test "$(readlink /proc/self/ns/net)" != "$(readlink /proc/$peer/ns/net)"
ip link set veth1 netns "$peer"
ip addr add 192.0.2.1/24 dev veth0
ip -6 addr add 2001:db8:1::1/64 dev veth0 nodad
ip link set veth0 up
nsenter -t "$peer" -n ip link set lo up
nsenter -t "$peer" -n ip link set veth1 up
nsenter -t "$peer" -n ip addr add 192.0.2.2/24 dev veth1
nsenter -t "$peer" -n ip addr add 192.0.2.3/24 dev veth1
nsenter -t "$peer" -n ip -6 addr add 2001:db8:1::2/64 dev veth1 nodad
nsenter -t "$peer" -n ip -6 addr add 2001:db8:1::3/64 dev veth1 nodad
nft -f "$1/filter.nft"
python3 -u - <<'PY' &
import os, socket, selectors
os.setgroups([])
os.setgid(65534)
os.setuid(65534)
sel = selectors.DefaultSelector()
for family, address in ((socket.AF_INET, "192.0.2.1"), (socket.AF_INET6, "2001:db8:1::1")):
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        s = socket.socket(family, kind)
        s.bind((address, 18443))
        if kind == socket.SOCK_STREAM:
            s.listen()
        sel.register(s, selectors.EVENT_READ, kind)
while True:
    for key, _ in sel.select():
        s = key.fileobj
        if key.data == socket.SOCK_STREAM:
            c, _ = s.accept()
            with c:
                try:
                    c.sendall(b"ok")
                except OSError:
                    pass
        else:
            data, addr = s.recvfrom(1024)
            try:
                s.sendto(b"ok", addr)
            except OSError:
                pass
PY
server=$!
trap 'kill "$server" "$peer" 2>/dev/null || true; wait "$server" "$peer" 2>/dev/null || true' EXIT
sleep 1
kill -0 "$server"
probe() {
    nsenter -t "$peer" -n python3 - "$1" <<'PY'
import socket, sys
expected = sys.argv[1] == "allow"
for family, source, target in ((socket.AF_INET, "192.0.2.2", "192.0.2.1"), (socket.AF_INET6, "2001:db8:1::2", "2001:db8:1::1")):
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        try:
            with socket.socket(family, kind) as s:
                s.settimeout(1)
                s.bind((source, 0))
                s.connect((target, 18443))
                if kind == socket.SOCK_DGRAM:
                    s.send(b"test")
                actual = s.recv(2) == b"ok"
        except OSError:
            actual = False
        ok = actual == expected
        print(f"{sys.argv[1]} {source} {'TCP' if kind == socket.SOCK_STREAM else 'UDP'} {'PASS' if ok else 'FAIL'}")
        if not ok:
            raise SystemExit(1)
PY
}
probe allow
nft -f "$1/emergency.nft"
probe deny
kill -0 "$server"
nft list table inet tt_emergency
nft delete table inet tt_emergency
probe allow
nft list chain inet tt_filter vpn_egress
echo "12/12 PASS"
SH
