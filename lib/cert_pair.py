"""Publish a Caddy-mode certificate directory while holding the cert lock."""
import ctypes
import grp
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

from lib import retention
from lib.endpoint_health import wait_ready
from lib.snapshots import sync_dir

NAMES = ("cert.pem", "key.pem")
UNIT = "trusttunnel.service"


def exchange(left, right):
    # Python's os.replace cannot replace a non-empty directory. Use Linux
    # RENAME_EXCHANGE or fail without falling back to two separate renames.
    rename = ctypes.CDLL(None, use_errno=True).renameat2
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                       ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    at_fdcwd, rename_exchange = -100, 2
    if rename(at_fdcwd, os.fsencode(left), at_fdcwd, os.fsencode(right), rename_exchange):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def service_active():
    state = subprocess.check_output(
        ["systemctl", "show", "-p", "ActiveState", "--value", UNIT],
        text=True, timeout=5).strip()
    if state not in {"active", "inactive", "failed"}:
        raise ValueError("unstable endpoint service state")
    return state == "active"


def action(verb):
    subprocess.run(["systemctl", verb, UNIT], check=True, timeout=60)


def source(lineage, stem):
    archive = lineage.parent.parent / "archive" / lineage.name
    path = (lineage / (stem + ".pem")).resolve(strict=True)
    if (path.parent != archive or not re.fullmatch(stem + r"[0-9]+\.pem", path.name)
            or not retention.owned(path, stat.S_ISREG)):
        raise ValueError("unexpected Certbot archive entry")
    return path


def check_target(root, gid):
    dest = root / "certs"
    for folder in (root, dest):
        if not retention.owned(folder, stat.S_ISDIR):
            raise ValueError("unsafe endpoint directory")
    entries = {p.name for p in dest.iterdir()}
    if entries and entries != set(NAMES):
        raise ValueError("partial or unmanaged certificate directory")
    for path in [dest] + [dest / name for name in entries]:
        if path != dest and not retention.owned(path, stat.S_ISREG):
            raise ValueError("unsafe deployed certificate file")
        info = path.lstat()
        if info.st_gid != gid or stat.S_IMODE(info.st_mode) != (0o750 if path == dest else 0o640):
            raise ValueError("unexpected certificate permissions")
    return bool(entries)


def copy_private(src, dst, gid, mode):
    with dst.open("xb") as stream:
        stream.write(src.read_bytes())
        stream.flush()
        os.fchown(stream.fileno(), os.geteuid(), gid)
        os.fchmod(stream.fileno(), mode)
        os.fsync(stream.fileno())


def service_gid():
    gid = grp.getgrnam("trusttunnel").gr_gid
    if gid == 0:
        raise ValueError("dedicated endpoint group required")
    return gid


def publish(root, lineage, verify, backups=Path("/var/backups/tt-server")):
    gid = service_gid()
    current = root / "certs"
    exists = check_target(root, gid)
    with tempfile.TemporaryDirectory(prefix=".pair-", dir=root) as tmp:
        parent = Path(tmp)
        candidate = parent / "certs"
        candidate.mkdir(mode=0o700)
        for stem, name in zip(("fullchain", "privkey"), NAMES):
            copy_private(source(lineage, stem), candidate / name, gid, 0o640)
        verify(lineage.name, candidate / NAMES[0], candidate / NAMES[1])
        if exists and all((current / n).read_bytes() == (candidate / n).read_bytes() for n in NAMES):
            print("CERTIFICATE UNCHANGED")
            return
        os.chown(candidate, os.geteuid(), gid)
        candidate.chmod(0o750)
        sync_dir(candidate)
        running = service_active()
        if running and not exists:
            raise ValueError("active endpoint missing certificate pair")
        if exists:
            if not retention.owned(backups, stat.S_ISDIR) or backups.stat().st_mode & 0o077:
                raise ValueError("private backup directory required")
            backup = Path(tempfile.mkdtemp(prefix="cert-", dir=backups))
            for name in NAMES:
                copy_private(current / name, backup / name, os.getegid(), 0o600)
            sync_dir(backup)
            sync_dir(backups)
        if running:
            action("stop")
        swapped = False
        try:
            exchange(current, candidate)
            swapped = True
            sync_dir(root)
            if running:
                action("start")
                wait_ready()
        except Exception:
            if swapped:
                if running:
                    action("stop")
                exchange(current, candidate)
                sync_dir(root)
            if running:
                action("start")
                wait_ready()
            raise
        if exists:
            retention.cleanup(retention.certificates, backups, backup)
        print("CERTIFICATE DEPLOYED")
