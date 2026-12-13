"""Create a private local configuration backup."""
import fcntl
import os
from pathlib import Path
import tarfile
import tempfile
from datetime import datetime, timezone
from lib.active_snapshot import active

def main():
    if os.geteuid() != 0:
        raise ValueError("root required")
    os.umask(0o077)
    dest = Path("/var/backups/tt-server")
    store = Path("/var/lib/tt-server/lists")
    with open("/run/lock/tt-server-cert.lock", "a") as certlock, (store / ".lock").open("a") as listlock:
        fcntl.flock(certlock, fcntl.LOCK_EX)
        fcntl.flock(listlock, fcntl.LOCK_EX)
        snapshot = active(store)
        required = [Path("/opt/trusttunnel"), Path("/etc/tt-server"), store / "active", snapshot]
        optional = [Path("/etc/letsencrypt"), Path("/etc/nginx"), Path("/var/www/tt-website")]
        optional += [Path("/etc/systemd/system") / name for name in (
            "trusttunnel.service", "tt-firewall-watch.service", "tt-firewall-watch.timer",
            "tt-firewall-stop.service", "tt-update.service", "tt-update.timer",
            "tt-cert-reconcile.service", "tt-cert-reconcile.timer")]
        fd, tmp = tempfile.mkstemp(prefix=".backup-", dir=dest)
        try:
            with os.fdopen(fd, "wb") as stream:
                with tarfile.open(fileobj=stream, mode="w:gz") as archive:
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
            print(f"BACKUP OK: {name}")
        finally:
            os.unlink(tmp)

if __name__ == "__main__":
    main()
