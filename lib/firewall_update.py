"""Fetch, stage and transactionally update the active IP snapshot."""
import argparse
import fcntl
import json
import os
import subprocess
import sys
import syslog
import tempfile
from pathlib import Path

from lib import retention
from lib.runtime_lock import runtime_lock
from lib.active_snapshot import active
from lib.snapshots import stage
from lib.nft_transaction import update
from lib.nft_guard import check
from lib.update_state import record

def main(force=False):
    if os.geteuid() != 0:
        raise ValueError("root required")
    os.umask(0o077)
    store = Path("/var/lib/tt-server/lists")
    with runtime_lock("update") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        tracked_refresh(store, force)
        retention.cleanup(retention.snapshots, store)


def tracked_refresh(store, force):
    if force:
        message = "FORCE=1: skipping relative coverage and prefix count checks for this refresh"
        syslog.openlog("tt-update")
        syslog.syslog(syslog.LOG_WARNING, message)
        print(message, file=sys.stderr)
    record(store, "running or interrupted", force)
    try:
        result = refresh(store, force)
    except Exception:
        record(store, "failed", force)
        raise
    record(store, "success", force, result.name)
    print(f"UPDATE OK: {result.name}")


def refresh(store, force):
    config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
    uid = int(subprocess.check_output(["id", "-u", "trusttunnel"]))
    params = (store, uid, config["interface"], config["addresses"], config["port"])
    check(*params)
    with tempfile.TemporaryDirectory(prefix="update-", dir="/var/cache/tt-server") as tmp:
        candidate = Path(tmp) / "candidate"
        subprocess.run(["bash", "scripts/fetch-lists.sh", str(candidate)], check=True)
        previous = active(store)
        snapshot = stage(candidate, store, None if force else previous, configured=config["addresses"])
        check(*params)
        if snapshot == previous and not (store / "pending").exists():
            return snapshot
        result = update(store, snapshot.name, force=force)
        check(*params)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--force", action="store_true", help="skip relative list change limits once")
    args = parser.parse_args()
    try:
        main(args.force)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"UPDATE FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
