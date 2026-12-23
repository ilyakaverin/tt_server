#!/bin/bash
# Disposable network namespace only. Deliberately block loopback in this fixture.
set -euo pipefail
cd "$(dirname "$0")/.."
unshare --net -- bash -eu <<'NS'
ip link set lo up
nft -f - <<'NFT'
table inet unrelated {
    chain input {
        type filter hook input priority filter; policy accept;
        tcp dport 22 accept
        iifname != "lo" tcp dport 2398 drop
    }
}
NFT
before=$(nft list table inet unrelated)
python3 -B - <<'PY'
import os
from pathlib import Path
import socket
import subprocess
import tempfile

from lib.nft_filter import render_filter

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "ipv4.txt").write_text("127.0.0.1/32\n")
    (root / "ipv6.txt").write_text("2001:db8::/32\n")
    rules = render_filter(root, 65534, "net0", ["192.0.2.1"], 8443)
    subprocess.run(["nft", "-f", "-"], text=True, input=rules, check=True)

host = "127.0.0.1"
# Create sockets after changing UID so nft sees the real socket owner.
reader, writer = os.pipe()
pid = os.fork()
if pid == 0:
    os.close(reader)
    os.setgroups([])
    os.setgid(65534)
    os.setuid(65534)
    with socket.socket() as server:
        server.settimeout(4)
        server.bind((host, 8443))
        server.listen()
        os.write(writer, b"1")
        conn, _ = server.accept()
        with conn:
            conn.sendall(b"reply")
    # UDP from the same source port must not inherit a TCP reply exception.
    with socket.socket(type=socket.SOCK_DGRAM) as sender:
        sender.bind((host, 8443))
        try:
            sender.sendto(b"blocked", (host, 18444))
        except PermissionError:
            pass
    os._exit(0)
os.close(writer)
with socket.socket(type=socket.SOCK_DGRAM) as target:
    target.bind((host, 18444))
    target.settimeout(.5)
    assert os.read(reader, 1) == b"1"
    with socket.create_connection((host, 8443), timeout=3) as client:
        assert client.recv(5, socket.MSG_WAITALL) == b"reply"
    assert os.waitpid(pid, 0)[1] == 0
    try:
        target.recv(32)
    except TimeoutError:
        pass
    else:
        raise AssertionError("UDP incorrectly allowed")
print("Local TCP reply and UDP isolation passed")
PY
test "$before" = "$(nft list table inet unrelated)"
echo 'Unrelated rules unchanged'
NS
