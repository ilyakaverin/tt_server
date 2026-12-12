"""Read-only endpoint diagnostics."""
import json
import subprocess
from pathlib import Path
from lib.nft_guard import check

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

    def listeners():
        config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
        pid = run("systemctl", "show", "-p", "MainPID", "--value", "trusttunnel.service")
        if pid == "0":
            raise ValueError("endpoint not running")
        for proto in ("-t", "-u"):
            output = run("ss", "-H", "-lnp", proto, f"sport = :{config['port']}")
            if f"pid={pid}," not in output:
                raise ValueError(f"missing endpoint listener ({proto})")

    probe("Environment", lambda: run("sh", "scripts/preflight.sh"))
    probe("Endpoint active", lambda: run("systemctl", "is-active", "trusttunnel.service"))
    probe("Watchdog timer active", lambda: run("systemctl", "is-active", "tt-firewall-watch.timer"))
    probe("Verified snapshot and live firewall", firewall)
    probe("Endpoint TCP and UDP listeners", listeners)
    probe("TLS certificate valid for at least 7 days", lambda: run("openssl", "x509", "-in", "/opt/trusttunnel/certs/cert.pem", "-noout", "-checkend", "604800"))
    if subprocess.run(["systemctl", "is-enabled", "--quiet", "nginx.service"]).returncode == 0:
        probe("Optional nginx active", lambda: run("systemctl", "is-active", "nginx.service"))
        probe("Optional local website", lambda: run("curl", "-fsS", "--max-time", "10", "-o", "/dev/null", "http://127.0.0.1:8080/"))
    print("DOCTOR FAILED" if failures else "DOCTOR OK")
    return int(bool(failures))

if __name__ == "__main__":
    raise SystemExit(main())
