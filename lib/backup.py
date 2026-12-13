"""Create a private local configuration backup."""
import fcntl
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
from datetime import datetime, timezone

from lib import retention
from lib.runtime_lock import runtime_lock
from lib.active_snapshot import NAMES, active
from lib.snapshots import sync_dir


def add_snapshot(archive, store, dest):
    """Freeze only the verified list files. Never compress under the store lock."""
    with tempfile.TemporaryDirectory(prefix=".lists-", dir=dest) as tmp:
        staged = Path(tmp)
        with (store / ".lock").open("r") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH)
            snapshot = active(store)
            copy = staged / snapshot.name
            copy.mkdir(mode=0o700)
            shutil.copy2(store / "active", staged / "active")
            for name in ("manifest.json", *NAMES):
                shutil.copy2(snapshot / name, copy / name)
        active(staged)
        for path in (staged / "active", copy):
            archive.add(path, arcname=str(store / path.name).lstrip("/"))


def main():
    if os.geteuid() != 0:
        raise ValueError("root required")
    os.umask(0o077)
    dest = Path("/var/backups/tt-server")
    store = Path("/var/lib/tt-server/lists")
    with runtime_lock("cert") as certlock:
        fcntl.flock(certlock, fcntl.LOCK_EX)
        required = [Path("/opt/trusttunnel"), Path("/etc/tt-server")]
        optional = [Path("/etc/letsencrypt"), Path("/etc/nginx"), Path("/var/www/tt-website")]
        optional += [Path("/etc/systemd/system") / name for name in (
            "trusttunnel.service", "tt-firewall-watch.service", "tt-firewall-watch.timer",
            "tt-firewall-stop.service", "tt-update.service", "tt-update.timer",
            "tt-cert-reconcile.service", "tt-cert-reconcile.timer")]
        fd, tmp = tempfile.mkstemp(prefix=".backup-", dir=dest)
        try:
            with os.fdopen(fd, "wb") as stream:
                with tarfile.open(fileobj=stream, mode="w:gz") as archive:
                    add_snapshot(archive, store, dest)
                    for path in required:
                        if not path.exists():
                            raise ValueError(f"missing required path: {path}")
                        archive.add(path, arcname=str(path).lstrip("/"))
                    for path in optional:
                        if path.exists():
                            archive.add(path, arcname=str(path).lstrip("/"))
                stream.flush()
                os.fsync(stream.fileno())
            with tarfile.open(tmp, "r:gz") as archive:
                for member in archive:
                    if member.isfile():
                        with archive.extractfile(member) as source:
                            while source.read(1024 * 1024):
                                pass
            name = dest / ("backup-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".tar.gz")
            os.link(tmp, name)
            sync_dir(dest)
        finally:
            os.unlink(tmp)
        print(f"BACKUP OK: {name}")
        retention.cleanup(retention.archives, dest, name)

if __name__ == "__main__":
    main()
