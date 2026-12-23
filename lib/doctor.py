"""Read-only endpoint diagnostics."""
import json
import subprocess
from pathlib import Path
from lib.nft_guard import check
from lib.endpoint_identity import check_identity
from lib.endpoint_config import checked_vpn
from lib.install_network import check_network
from lib.endpoint_health import listeners, managed_port
from lib.caddy_health import route, EXTERNAL
from lib.caddy_endpoint import validate
from lib.cert_deploy import managed_lineage
from lib.update_state import check_refresh


def certificate_matches(root):
    managed = managed_lineage(root) / "fullchain.pem"
    if (root / "certs/cert.pem").read_bytes() != managed.read_bytes():
        raise ValueError("deployed certificate differs from Certbot")


def check_timer(name):
    enabled = subprocess.check_output(["systemctl", "is-enabled", name], text=True).strip()
    if enabled != "enabled":
        raise ValueError(f"{name} not persistently enabled")
    subprocess.run(["systemctl", "is-active", "--quiet", name], check=True)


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

    def network():
        check_network(json.loads(Path("/etc/tt-server/firewall.json").read_text()))

    def firewall():
        config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
        uid = int(run("id", "-u", "trusttunnel"))
        check(Path("/var/lib/tt-server/lists"), uid, config["interface"], config["addresses"], config["port"])

    def lists():
        config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
        check_refresh(Path("/var/lib/tt-server/lists"), config.get("max_list_age_hours", 72))

    probe("Environment", lambda: run("sh", "scripts/preflight.sh"))
    probe("Default interface and IPv4/IPv6 addresses", network)
    probe("Direct forwarding and private network policy", checked_vpn)
    probe("Endpoint active", lambda: run("systemctl", "is-active", "trusttunnel.service"))
    probe("Endpoint unit and process UIDs", lambda: check_identity(int(run("id", "-u", "trusttunnel"))))
    for name in ("tt-firewall-watch.timer", "tt-update.timer", "certbot.timer", "tt-cert-reconcile.timer"):
        probe(f"{name} enabled and active", lambda name=name: check_timer(name))
    probe("Last list update and freshness", lists)
    probe("Verified snapshot and live firewall", firewall)
    try:
        port = managed_port()
    except (OSError, ValueError, KeyError, TypeError):
        port = None
        failures.append("listener mode")
        print("FAIL: invalid or unavailable listener configuration")
    if port == 8443:
        probe("Local HTTP/2 configuration and authentication", validate)
        probe("Endpoint TCP 127.0.0.1:8443", listeners)
        probe("Caddy active", lambda: run("systemctl", "is-active", "caddy.service"))
        probe("Local Caddy SNI, certificate and HTTP/2", route)
    elif port == 443:
        probe("Endpoint TCP and UDP listeners", listeners)
    probe("TLS certificate valid for at least 21 days", lambda: run("openssl", "x509", "-in", "/opt/trusttunnel/certs/cert.pem", "-noout", "-checkend", "1814400"))
    probe("TLS certificate matches Certbot", lambda: certificate_matches(Path("/opt/trusttunnel")))
    if port == 443 and subprocess.run(["systemctl", "is-enabled", "--quiet", "nginx.service"]).returncode == 0:
        probe("Optional nginx active", lambda: run("systemctl", "is-active", "nginx.service"))
        probe("Optional local website", lambda: run("curl", "-fsS", "--max-time", "10", "-o", "/dev/null", "http://127.0.0.1:8080/"))
    print(EXTERNAL)
    print("DOCTOR FAILED" if failures else "DOCTOR OK")
    return int(bool(failures))

if __name__ == "__main__":
    raise SystemExit(main())
