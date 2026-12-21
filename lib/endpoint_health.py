"""Endpoint readiness shared by diagnostics, certificate deployment and website setup."""
import json
from pathlib import Path
import subprocess
import sys
import time


def managed_port():
    port = json.loads(Path("/etc/tt-server/firewall.json").read_text())["port"]
    if type(port) is not int or port not in (443, 8443):
        raise ValueError("unsupported endpoint port")
    return port


def main_pid(unit):
    pid = subprocess.check_output(
        ["systemctl", "show", "-p", "MainPID", "--value", unit],
        text=True, timeout=3).strip()
    if not pid.isdecimal() or int(pid) == 0:
        raise ValueError(f"{unit} not running")
    return pid


def check_local_listener(pid):
    rows = subprocess.check_output(
        ["ss", "-H", "-lnptu", "sport = :8443"], text=True, timeout=3).splitlines()
    tcp = []
    for row in rows:
        fields = row.split()
        if fields[:2] == ["tcp", "LISTEN"]:
            if f"pid={pid}," not in row or row.count("pid=") != 1 or len(fields) < 6:
                raise ValueError("unexpected TCP listener on 8443")
            tcp.append(fields[4])
        elif f"pid={pid}," in row:
            raise ValueError("unexpected endpoint UDP listener on 8443")
    if tcp != ["127.0.0.1:8443"]:
        raise ValueError("expected only 127.0.0.1:8443 TCP")


def listeners():
    port = managed_port()
    pid = main_pid("trusttunnel.service")
    if port == 8443:
        return check_local_listener(pid)
    for proto in ("-t", "-u"):
        output = subprocess.check_output(
            ["ss", "-H", "-lnp", proto, f"sport = :{port}"],
            text=True, timeout=3)
        if f"pid={pid}," not in output:
            raise ValueError(f"missing endpoint listener ({proto})")


def wait_ready():
    deadline = time.monotonic() + 10
    while True:
        try:
            subprocess.run(["systemctl", "is-active", "--quiet", "trusttunnel.service"],
                           check=True, timeout=3)
            listeners()
            return
        except (ValueError, subprocess.SubprocessError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(1)


if __name__ == "__main__":
    try:
        wait_ready()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f"Endpoint readiness failed: {exc}")
