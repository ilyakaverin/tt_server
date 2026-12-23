"""On-demand local checks. Never infer public reachability from a local probe."""
from pathlib import Path
import socket
import ssl
import subprocess

from lib.cert_deploy import managed_lineage
from lib.endpoint_health import listeners, managed_port, main_pid

EXTERNAL = "External VPN reachability: not tested (requires an off-host client)"


def check_tls(hostname, pem, port, *, cafile=None):
    context = ssl.create_default_context(cafile=cafile)
    context.set_alpn_protocols(["h2"])
    leaf = pem.split("-----END CERTIFICATE-----", 1)[0] + "-----END CERTIFICATE-----"
    expected = ssl.PEM_cert_to_DER_cert(leaf)
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        with context.wrap_socket(sock, server_hostname=hostname) as connection:
            if connection.selected_alpn_protocol() != "h2":
                raise ValueError("HTTP/2 not negotiated")
            if connection.getpeercert(binary_form=True) != expected:
                raise ValueError("served leaf differs from deployed certificate")


def route():
    pid = main_pid("caddy.service")
    rows = subprocess.check_output(
        ["ss", "-H", "-ltnp", "sport = :443"], text=True, timeout=3).splitlines()
    if not rows or any(f"pid={pid}," not in row or row.count("pid=") != 1 for row in rows):
        raise ValueError("Caddy does not exclusively own TCP 443")
    root = Path("/opt/trusttunnel")
    hostname = managed_lineage(root).name
    pem = (root / "certs/cert.pem").read_text(encoding="ascii")
    check_tls(hostname, pem, 443)


def status():
    try:
        port = managed_port()
    except (OSError, ValueError, KeyError, TypeError):
        port = None
    units = ["trusttunnel.service", "tt-firewall-watch.timer"]
    if port:
        units.append("caddy.service" if port == 8443 else "nginx.service")
    for unit in units:
        result = subprocess.run(["systemctl", "is-active", unit], capture_output=True,
                                text=True, timeout=5)
        print(f"{unit}: {result.stdout.strip() or 'unknown'}")
    if port is None:
        print("Listener mode unknown: check firewall.json and permissions")
    else:
        checks = [("Endpoint TCP and UDP", listeners)]
        if port == 8443:
            checks = [("Endpoint TCP 127.0.0.1:8443", listeners),
                      ("Local Caddy SNI, certificate and HTTP/2", route)]
        for label, probe in checks:
            try:
                probe()
            except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
                print(f"{label}: not verified (run make doctor)")
            else:
                print(f"{label}: OK")
    print(EXTERNAL)


if __name__ == "__main__":
    status()
