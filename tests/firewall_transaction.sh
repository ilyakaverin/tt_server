#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
unshare --net -- python3 - <<'PY'
import json
import subprocess
import tempfile
from pathlib import Path
from tests.snapshot_fixture import stage
from lib.active_snapshot import active, commit_pointer
from lib.nft_filter import render_filter
from lib.nft_update import render_update
from lib.nft_transaction import update, recover, apply

def nft(rules):
    subprocess.run(["nft", "-f", "-"], input=rules, text=True, check=True)

def sets():
    return tuple(json.loads(subprocess.check_output(
        ["nft", "-j", "list", "set", "inet", "tt_filter", name]
    ))["nftables"][-1]["set"]["elem"] for name in ("blocked_v4", "blocked_v6"))

def chains():
    return tuple(subprocess.check_output(["nft", "list", "chain", "inet", "tt_filter", name]) for name in ("vpn_ingress", "vpn_egress"))

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    store = root / "store"
    candidate = root / "candidate"
    candidate.mkdir()
    def write(v4, v6):
        (candidate / "ipv4.txt").write_text(v4)
        (candidate / "ipv6.txt").write_text(v6)
    write("192.0.2.0/24\n", "2001:db8:1::/48\n")
    old = stage(candidate, store)
    nft(render_filter(old, 65534, "net0", ["192.0.2.10", "2001:db8:1::10"]))
    commit_pointer(store, old.name)
    before = sets()
    original_chains = chains()
    write("192.0.2.0/24\n198.51.100.0/26\n", "2001:db8:1::/48\n2001:db8:2::/50\n")
    new = stage(candidate, store, old)
    update(store, new.name)
    after = sets()
    assert all(a != b for a, b in zip(before, after))
    assert active(store) == new and not (store / "pending").exists()
    assert chains() == original_chains
    print("DUAL STACK UPDATE: PASS", flush=True)

    def invalid(path):
        if path == old:
            try:
                nft(render_update(path) + "\nflush set inet tt_filter nonexistent_set\n")
            except subprocess.CalledProcessError:
                assert sets() == after
                print("KERNEL ATOMIC REJECTION: PASS", flush=True)
                raise
            raise AssertionError("invalid transaction accepted")
        apply(path)
    try:
        update(store, old.name, invalid)
    except subprocess.CalledProcessError:
        pass
    else:
        raise AssertionError("update did not fail")
    assert sets() == after and active(store) == new
    assert not (store / "pending").exists()
    print("COORDINATOR ROLLBACK: PASS", flush=True)

    (store / "pending").write_text(old.name + "\n")
    apply(old)
    assert sets() == before
    recover(store)
    assert sets() == after and active(store) == new
    assert not (store / "pending").exists()
    assert chains() == original_chains
    print("PENDING RECOVERY: PASS", flush=True)
    print("CHAINS PRESERVED: PASS")
PY
