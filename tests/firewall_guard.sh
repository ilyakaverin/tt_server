#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export TEST_PORT="${1:-443}"
unshare --net -- python3 - <<'PY'
import os
import subprocess
import tempfile
from pathlib import Path
from tests.snapshot_fixture import stage
from lib.nft_activate import activate
from lib.nft_guard import check

def nft(*args):
    subprocess.run(["nft", *args], check=True)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    candidate = root / "candidate"
    candidate.mkdir()
    (candidate / "ipv4.txt").write_text("192.0.2.0/24\n")
    (candidate / "ipv6.txt").write_text("2001:db8::/32\n")
    store = root / "store"
    snapshot = stage(candidate, store)
    args = (store, 65534, "net0", ["192.0.2.10"], int(os.environ["TEST_PORT"]))
    activate(*args, identifier=snapshot.name)
    check(*args)
    print("VALID FIREWALL: PASS", flush=True)
    for label, command in (
        ("EMPTY SET", ("flush", "set", "inet", "tt_filter", "blocked_v4")),
        ("MISSING RULES", ("flush", "chain", "inet", "tt_filter", "vpn_egress")),
        ("MISSING TABLE", ("delete", "table", "inet", "tt_filter")),
    ):
        nft(*command)
        try:
            check(*args)
        except (ValueError, subprocess.CalledProcessError):
            print(label + " REJECTED: PASS", flush=True)
        else:
            raise AssertionError(label + " accepted")
        activate(*args)
        check(*args)
    print("RESTORED FIREWALL: PASS")
PY
