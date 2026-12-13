"""Persist the last refresh result without touching the active snapshot."""
import json
import os
from pathlib import Path
import tempfile
import time

from lib.active_snapshot import ID, read_regular
from lib.snapshots import sync_dir


def record(store, result, force, snapshot=None):
    state = {"result": result, "forced": force, "time": int(time.time()), "snapshot": snapshot}
    fd, tmp = tempfile.mkstemp(prefix=".update-", dir=store)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(state, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, store / "update.json")
        sync_dir(store)
    finally:
        Path(tmp).unlink(missing_ok=True)


def check_refresh(store, max_hours):
    if type(max_hours) is not int or max_hours < 1:
        raise ValueError("max_list_age_hours must be a positive integer")
    pointer = store / "active"
    identifier = read_regular(pointer, 65).decode("ascii").rstrip("\n")
    if not ID.fullmatch(identifier):
        raise ValueError("invalid active snapshot")
    try:
        state = json.loads(read_regular(store / "update.json", 4096))
    except FileNotFoundError:
        # Fresh install or upgrade from a version without update tracking.
        timestamp = pointer.stat().st_mtime
        label = "no refresh recorded, using activation time"
    else:
        if state["result"] != "success":
            raise ValueError(f"last update {state['result']}, inspect tt-update.service or retry make update")
        if state["snapshot"] != identifier:
            raise ValueError("last successful refresh does not match active snapshot")
        timestamp = state["time"]
        if type(timestamp) is not int:
            raise ValueError("invalid update timestamp")
        label = "successful forced refresh" if state["forced"] else "successful refresh"
    age = (time.time() - timestamp) / 3600
    if not 0 <= age <= max_hours:
        raise ValueError(f"active list age {age:.1f} h outside 0..{max_hours} h")
    print(f"Active lists: {label}, age {age:.1f} h, limit {max_hours} h")
