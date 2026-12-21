#!/bin/bash
# Run only in disposable network namespaces.
set -euo pipefail
cd "$(dirname "$0")/.."
export TEST_PORT="${1:-443}"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
printf '192.0.2.2/32\n' > "$work/ipv4.txt"
printf '2001:db8:1::2/128\n' > "$work/ipv6.txt"
python3 -m lib.nft_filter "$work" --port "$TEST_PORT" --uid 65534 --interface veth0 --address 192.0.2.1 --address 2001:db8:1::1 > "$work/filter.nft"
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
nsenter -t "$peer" -n python3 -u - <<'PY' &
import socket, selectors
sel = selectors.DefaultSelector()
for family, addresses in ((socket.AF_INET, ("192.0.2.2", "192.0.2.3")), (socket.AF_INET6, ("2001:db8:1::2", "2001:db8:1::3"))):
    for address in addresses:
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            s = socket.socket(family, kind)
            if family == socket.AF_INET6:
                s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            s.bind((address, 18444))
            if kind == socket.SOCK_STREAM:
                s.listen()
            sel.register(s, selectors.EVENT_READ, kind)
while True:
    for key, _ in sel.select():
        s = key.fileobj
        if key.data == socket.SOCK_STREAM:
            c, _ = s.accept()
            with c:
                c.sendall(b"ok")
        else:
            data, addr = s.recvfrom(1024)
            s.sendto(b"ok", addr)
PY
server=$!
trap 'kill "$server" "$peer" 2>/dev/null || true; wait "$server" "$peer" 2>/dev/null || true' EXIT
sleep 1
python3 - <<'PY'
import os, socket
for uid in (0, 65533, 65534):
    for family, addresses in ((socket.AF_INET, ("192.0.2.2", "192.0.2.3")), (socket.AF_INET6, ("2001:db8:1::2", "2001:db8:1::3"))):
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            for index, address in enumerate(addresses):
                expected = uid != 65534 or index == 1
                pid = os.fork()
                if pid == 0:
                    os.setgroups([])
                    os.setgid(uid)
                    os.setuid(uid)
                    try:
                        with socket.socket(family, kind) as s:
                            s.settimeout(1)
                            s.connect((address, 18444))
                            if kind == socket.SOCK_DGRAM:
                                s.send(b"test")
                            actual = s.recv(2) == b"ok"
                    except OSError:
                        actual = False
                    ok = actual == expected
                    print(f"UID={uid} {address} {'TCP' if kind == socket.SOCK_STREAM else 'UDP'} {'PASS' if ok else 'FAIL'}", flush=True)
                    os._exit(0 if ok else 1)
                _, status = os.waitpid(pid, 0)
                if status:
                    raise SystemExit(1)
print("24/24 PASS")
PY
nft list chain inet tt_filter vpn_egress
SH
