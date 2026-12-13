"""Fetch, stage and transactionally update the active IP snapshot."""
import fcntl
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from lib.active_snapshot import active
from lib.snapshots import stage
from lib.nft_transaction import update
from lib.nft_guard import check

def main():
    if os.geteuid() != 0:
        raise ValueError("root required")
    os.umask(0o077)
    store = Path("/var/lib/tt-server/lists")
    with open("/run/lock/tt-server-update.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
        uid = int(subprocess.check_output(["id", "-u", "trusttunnel"]))
        params = (store, uid, config["interface"], config["addresses"], config["port"])
        check(*params)
        with tempfile.TemporaryDirectory(prefix="update-", dir="/var/cache/tt-server") as tmp:
            candidate = Path(tmp) / "candidate"
            subprocess.run(["bash", "scripts/fetch-lists.sh", str(candidate)], check=True)
            previous = active(store)
            snapshot = stage(candidate, store, previous, configured=config["addresses"])
            check(*params)
            if snapshot == previous and not (store / "pending").exists():
                print("UPDATE OK: snapshot unchanged")
                return
            result = update(store, snapshot.name)
            check(*params)
            print(f"UPDATE OK: {result.name}")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"UPDATE FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
