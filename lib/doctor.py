"""Read-only endpoint diagnostics."""
import json
import subprocess
from pathlib import Path
from lib.nft_guard import check
from lib.endpoint_identity import check_identity
from lib.endpoint_health import listeners
from lib.cert_deploy import managed_lineage


def certificate_matches(root):
    managed = managed_lineage(root) / "fullchain.pem"
    if (root / "certs/cert.pem").read_bytes() != managed.read_bytes():
        raise ValueError("deployed certificate differs from Certbot")


def main():
    failures = []
    def probe(label, fn):
        try:
            fn()
            print("PASS:", label)
        except Exception as exc:
            failures.append(label)
            print("FAIL:", label, "-", exc)

    def run(*args):
        return subprocess.check_output(args, text=True).strip()

    def firewall():
        config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
        uid = int(run("id", "-u", "trusttunnel"))
        check(Path("/var/lib/tt-server/lists"), uid, config["interface"], config["addresses"], config["port"])

    probe("Environment", lambda: run("sh", "scripts/preflight.sh"))
    probe("Endpoint active", lambda: run("systemctl", "is-active", "trusttunnel.service"))
    probe("Endpoint unit and process UIDs", lambda: check_identity(int(run("id", "-u", "trusttunnel"))))
    probe("Watchdog timer active", lambda: run("systemctl", "is-active", "tt-firewall-watch.timer"))
    probe("Verified snapshot and live firewall", firewall)
    probe("Endpoint TCP and UDP listeners", listeners)
    probe("TLS certificate valid for at least 21 days", lambda: run("openssl", "x509", "-in", "/opt/trusttunnel/certs/cert.pem", "-noout", "-checkend", "1814400"))
    probe("TLS certificate matches Certbot", lambda: certificate_matches(Path("/opt/trusttunnel")))
    if subprocess.run(["systemctl", "is-enabled", "--quiet", "nginx.service"]).returncode == 0:
        probe("Optional nginx active", lambda: run("systemctl", "is-active", "nginx.service"))
        probe("Optional local website", lambda: run("curl", "-fsS", "--max-time", "10", "-o", "/dev/null", "http://127.0.0.1:8080/"))
    print("DOCTOR FAILED" if failures else "DOCTOR OK")
    return int(bool(failures))

if __name__ == "__main__":
    raise SystemExit(main())
