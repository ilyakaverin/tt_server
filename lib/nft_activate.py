"""Initial activation and offline restoration; endpoint must be stopped."""
import argparse
import fcntl
import os
import subprocess
from pathlib import Path
from lib.active_snapshot import active, verify, commit_pointer
from lib.nft_filter import render_filter
from lib.snapshots import sync_dir


def activate(store, uid, interface, addresses, port=443, identifier=None):
    with (store / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pointer = store / "active"
        if identifier is not None:
            if os.path.lexists(pointer) or os.path.lexists(store / "pending"):
                raise ValueError("initial activation requires an uninitialized store")
            snapshot = verify(store, identifier)
        else:
            snapshot = active(store)
        rules = render_filter(snapshot, uid, interface, addresses, port)
        # nft destroy is idempotent on supported nftables versions.
        rules = "destroy table inet tt_filter\n" + rules
        for flags in (["-c"], []):
            subprocess.run(["nft", *flags, "-f", "-"], input=rules, text=True, check=True)
        if identifier is not None:
            commit_pointer(store, identifier)
        (store / "pending").unlink(missing_ok=True)
        sync_dir(store)
        return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("--initial")
    parser.add_argument("--uid", type=int, required=True)
    parser.add_argument("--interface", required=True)
    parser.add_argument("--address", action="append", required=True)
    parser.add_argument("--port", type=int, default=443)
    args = parser.parse_args()
    print(activate(args.store, args.uid, args.interface, args.address, args.port, args.initial))


if __name__ == "__main__":
    main()
