"""Deploy the managed certificate for a single configured main host."""
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import tomllib
import sys

from lib import retention
from lib.runtime_lock import runtime_lock
from lib.endpoint_health import wait_ready, managed_port
from lib import cert_pair

def run(*args):
    return subprocess.check_output(args)

def managed_lineage(root):
    hosts = tomllib.loads((root / "hosts.toml").read_text())["main_hosts"]
    if len(hosts) != 1:
        raise ValueError("single main host required")
    host = hosts[0]
    domain = host["hostname"]
    if not domain or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-" for c in domain) or domain in (".", ".."):
        raise ValueError("invalid hostname")
    if (host["cert_chain_path"], host["private_key_path"]) != ("certs/cert.pem", "certs/key.pem"):
        raise ValueError("unsupported certificate layout")
    return Path("/etc/letsencrypt/live") / domain

def verify_pair(domain, newcert, newkey):
    run("openssl", "x509", "-in", str(newcert), "-noout", "-checkend", "604800")
    run("openssl", "verify", "-purpose", "sslserver", "-verify_hostname", domain, "-untrusted", str(newcert), str(newcert))
    if run("openssl", "x509", "-in", str(newcert), "-pubkey", "-noout") != run("openssl", "pkey", "-in", str(newkey), "-passin", "pass:", "-pubout"):
        raise ValueError("certificate/key mismatch")


def main():
    if os.geteuid() != 0:
        raise ValueError("root required")
    os.umask(0o077)
    root = Path("/opt/trusttunnel")
    lineage = managed_lineage(root)
    domain = lineage.name
    if os.environ.get("RENEWED_LINEAGE", str(lineage)) != str(lineage):
        print("Certificate skipped: RENEWED_LINEAGE differs from the configured host. Check certbot certificates.", file=sys.stderr)
        return
    cert, key = root / "certs/cert.pem", root / "certs/key.pem"
    with runtime_lock("cert") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        # Both generated layouts start with an empty, group-readable certs directory.
        # Keep the existing renewal path for already provisioned standalone servers.
        if managed_port() == 8443 or not any(cert.parent.iterdir()):
            return cert_pair.publish(root, lineage, verify_pair)
        with tempfile.TemporaryDirectory(prefix=".deploy-", dir=cert.parent) as tmp:
            work = Path(tmp)
            newcert, newkey = work / "cert.pem", work / "key.pem"
            shutil.copyfile(lineage / "fullchain.pem", newcert)
            shutil.copyfile(lineage / "privkey.pem", newkey)
            verify_pair(domain, newcert, newkey)
            if cert.read_bytes() == newcert.read_bytes() and key.read_bytes() == newkey.read_bytes():
                print("CERTIFICATE UNCHANGED")
                return
            backup = Path(tempfile.mkdtemp(prefix="cert-", dir="/var/backups/tt-server"))
            for old, new in ((cert, newcert), (key, newkey)):
                shutil.copy2(old, backup / old.name)
                os.chown(new, 0, old.stat().st_gid)
                new.chmod(0o640)
            running = subprocess.run(["systemctl", "is-active", "--quiet", "trusttunnel.service"]).returncode == 0
            try:
                if running:
                    run("systemctl", "stop", "trusttunnel.service")
                os.replace(newcert, cert)
                os.replace(newkey, key)
                if running:
                    run("systemctl", "start", "trusttunnel.service")
                    wait_ready()
            except Exception:
                run("systemctl", "stop", "trusttunnel.service")
                for old in (cert, key):
                    restored = work / ("restore-" + old.name)
                    shutil.copy2(backup / old.name, restored)
                    shutil.chown(restored, user="root", group="trusttunnel")
                    restored.chmod(0o640)
                    os.replace(restored, old)
                if running:
                    run("systemctl", "start", "trusttunnel.service")
                raise
            print("CERTIFICATE DEPLOYED")
            retention.cleanup(retention.certificates, backup.parent, backup)

if __name__ == "__main__":
    main()
