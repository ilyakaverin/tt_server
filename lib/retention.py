"""Best-effort retention after successful operations in private project stores."""
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import sys
import time

from lib.active_snapshot import ID, NAMES, active, read_regular, verify

CONFIG = Path(__file__).resolve().parents[1] / "config/retention.json"
ARCHIVE = re.compile(r"backup-[0-9]{8}T[0-9]{12}Z\.tar\.gz")
CERT = re.compile(r"cert-[a-z0-9_]{8}")
STAGE = re.compile(r"\.stage-[a-z0-9_]{8}")
FILES = {"manifest.json", *NAMES}


def cleanup(action, directory, *args):
    """Failure must not roll back a successful update, backup or deployment."""
    try:
        if not owned(directory, stat.S_ISDIR):
            raise ValueError("unsafe retention directory")
        policy = json.loads(CONFIG.read_text())
        for key in ("extra_snapshots", "backup_count", "certificate_grace_days", "stage_grace_hours"):
            if type(policy[key]) is not int or policy[key] < 1:
                raise ValueError(f"invalid retention setting: {key}")
        removed = action(directory, policy, *args)
        if removed:
            print(f"Retention: removed {removed} entries ({action.__name__})")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"WARNING: {action.__name__} retention incomplete: {exc}", file=sys.stderr)


def owned(path, kind):
    info = path.lstat()
    return (kind(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & 0o022 and (not stat.S_ISREG(info.st_mode) or info.st_nlink == 1))


def matches(directory, pattern, kind):
    return [p for p in directory.iterdir() if pattern.fullmatch(p.name) and owned(p, kind)]


def remove_files(directory, expected, partial=False):
    """Only unlink recognized regular files. Never recursively follow a tree."""
    files = list(directory.iterdir())
    names = {p.name for p in files}
    if not names <= expected or (not partial and names != expected):
        return False
    if not all(owned(p, stat.S_ISREG) for p in files):
        return False
    for path in files:
        path.unlink()
    directory.rmdir()
    return True


def remove_stage(path):
    children = list(path.iterdir())
    if children:
        nested = path / "snapshot"
        if children != [nested] or not owned(nested, stat.S_ISDIR):
            return False
        if not remove_files(nested, FILES, partial=True):
            return False
    path.rmdir()
    return True


def snapshots(store, policy):
    with (store / ".lock").open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.path.lexists(store / "pending"):
            return 0
        current = active(store)
        previous = store / "previous"
        removed = 0
        deadline = time.monotonic() + 2
        if os.path.lexists(previous):
            raw = read_regular(previous, 65).decode("ascii")
            if not raw.endswith("\n"):
                raise ValueError("invalid previous pointer")
            prior = verify(store, raw[:-1])
            if prior == current:
                return 0
            others = [p for p in matches(store, ID, stat.S_ISDIR) if p not in (current, prior)]
            others.sort(key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True)
            for path in others[policy["extra_snapshots"]:]:
                if time.monotonic() >= deadline:
                    return removed
                removed += remove_files(path, FILES)
        cutoff = int(time.time()) - policy["stage_grace_hours"] * 3600
        for path in matches(store, STAGE, stat.S_ISDIR):
            if time.monotonic() >= deadline:
                break
            if path.stat().st_mtime < cutoff:
                removed += remove_stage(path)
        return removed


def certificates(dest, policy, newest):
    # Caller holds the certificate lock and has completed deployment.
    cutoff = int(time.time()) - policy["certificate_grace_days"] * 86400
    removed = 0
    for path in matches(dest, CERT, stat.S_ISDIR):
        if path != newest and path.stat().st_mtime < cutoff:
            removed += remove_files(path, {"cert.pem", "key.pem"})
    return removed


def archives(dest, policy, newest):
    # Caller holds the certificate lock. Always protect the newly published file.
    others = [p for p in matches(dest, ARCHIVE, stat.S_ISREG) if p != newest]
    others.sort(reverse=True)
    expired = others[policy["backup_count"] - 1:]
    for path in expired:
        path.unlink()
    return len(expired)
