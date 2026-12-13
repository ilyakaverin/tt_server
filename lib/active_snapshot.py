"""Verify snapshots and persist a committed pointer; does not apply firewall rules."""
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path
from lib.snapshots import load, sync_dir

ID = re.compile(r"[0-9a-f]{64}")
NAMES = ("ipv4.txt", "ipv6.txt")


def read_regular(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("not a regular file")
        data = stream.read(limit + 1)
        if len(data) > limit:
            raise ValueError("file too large")
        return data


def verify(store, identifier):
    if not ID.fullmatch(identifier):
        raise ValueError("invalid snapshot identifier")
    directory = store / identifier
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("invalid snapshot directory")
    raw = read_regular(directory / "manifest.json", 4096)
    if hashlib.sha256(raw).hexdigest() != identifier:
        raise ValueError("manifest identifier mismatch")
    manifest = json.loads(raw)
    if not isinstance(manifest, dict) or set(manifest) != set(NAMES):
        raise ValueError("invalid manifest")
    for name in NAMES:
        if hashlib.sha256(read_regular(directory / name, 16 * 1024 * 1024)).hexdigest() != manifest[name]:
            raise ValueError("snapshot checksum mismatch")
    load(directory)
    return directory


def active(store):
    identifier = read_regular(store / "active", 65).decode("ascii")
    if not identifier.endswith("\n"):
        raise ValueError("invalid active pointer")
    return verify(store, identifier[:-1])


def commit_pointer(store, identifier):
    """Caller must hold store/.lock and confirm successful kernel application."""
    verify(store, identifier)
    if os.path.lexists(store / "active"):
        previous = read_regular(store / "active", 65).decode("ascii")
        if not previous.endswith("\n") or not ID.fullmatch(previous[:-1]):
            raise ValueError("invalid active pointer")
        if previous[:-1] != identifier:
            _write_pointer(store, "previous", previous[:-1])
    _write_pointer(store, "active", identifier)


def _write_pointer(store, pointer, identifier):
    fd, name = tempfile.mkstemp(prefix=f".{pointer}-", dir=store)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write((identifier + "\n").encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, store / pointer)
        sync_dir(store)
    finally:
        Path(name).unlink(missing_ok=True)
