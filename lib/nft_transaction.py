"""Transactional set updates. Recovery requires existing filter chains."""
import fcntl
import os
import subprocess
from pathlib import Path
from lib.active_snapshot import active, verify, commit_pointer, read_regular
from lib.snapshots import sync_dir, write_file, validate, load
from lib.nft_update import render_update


def apply(directory):
    rules = render_update(directory)
    subprocess.run(["nft", "-c", "-f", "-"], input=rules, text=True, check=True)
    subprocess.run(["nft", "-f", "-"], input=rules, text=True, check=True)


def recover_locked(store, apply_rules):
    current = active(store)
    apply_rules(current)
    (store / "pending").unlink(missing_ok=True)
    sync_dir(store)
    return current


def recover(store, apply_rules=apply):
    with (store / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return recover_locked(store, apply_rules)


def update(store, identifier, apply_rules=apply, *, force=False):
    with (store / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        pending = store / "pending"
        if os.path.lexists(pending):
            recover_locked(store, apply_rules)
        previous = active(store)
        candidate = verify(store, identifier)
        if not force:
            validate(load(candidate), load(previous))
        if candidate == previous:
            return recover_locked(store, apply_rules)
        write_file(pending, (identifier + "\n").encode("ascii"))
        sync_dir(store)
        try:
            apply_rules(candidate)
            commit_pointer(store, identifier)
        except Exception:
            recover_locked(store, apply_rules)
            raise
        pending.unlink()
        sync_dir(store)
        return candidate
