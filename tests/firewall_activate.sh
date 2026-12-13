#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
unshare --net -- python3 - <<'PY'
import subprocess
import tempfile
from pathlib import Path
from tests.snapshot_fixture import stage
from lib.active_snapshot import active
from lib.nft_activate import activate

def nft(*args):
    return subprocess.check_output(["nft", *args])

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    candidate = root / "candidate"
    candidate.mkdir()
    (candidate / "ipv4.txt").write_text("192.0.2.0/24\n")
    (candidate / "ipv6.txt").write_text("2001:db8::/32\n")
    store = root / "store"
    snapshot = stage(candidate, store)
    args = (store, 65534, "net0", ["192.0.2.10"])
    nft("add", "table", "inet", "unrelated")
    nft("add", "table", "inet", "tt_emergency")
    activate(*args, identifier=snapshot.name)
    assert active(store) == snapshot
    before = nft("list", "table", "inet", "tt_filter")
    print("INITIAL ACTIVATION: PASS")
    nft("delete", "table", "inet", "tt_filter")
    activate(*args)
    assert nft("list", "table", "inet", "tt_filter") == before
    print("OFFLINE RESTORE: PASS")
    activate(*args)
    assert nft("list", "table", "inet", "tt_filter") == before
    print("REPLACEMENT: PASS")
    (snapshot / "ipv4.txt").write_text("198.51.100.0/24\n")
    try:
        activate(*args)
    except ValueError:
        pass
    else:
        raise AssertionError("corruption accepted")
    assert nft("list", "table", "inet", "tt_filter") == before
    print("CORRUPTION REJECTION: PASS")
    nft("list", "table", "inet", "unrelated")
    nft("list", "table", "inet", "tt_emergency")
    print("OTHER TABLES PRESERVED: PASS")
PY
