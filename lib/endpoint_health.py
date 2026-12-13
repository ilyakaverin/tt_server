"""Endpoint readiness shared by diagnostics, certificate deployment and website setup."""
import json
from pathlib import Path
import subprocess
import sys
import time


def listeners():
    config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
    pid = subprocess.check_output(
        ["systemctl", "show", "-p", "MainPID", "--value", "trusttunnel.service"],
        text=True, timeout=3).strip()
    if not pid.isdecimal() or int(pid) == 0:
        raise ValueError("endpoint not running")
    for proto in ("-t", "-u"):
        output = subprocess.check_output(
            ["ss", "-H", "-lnp", proto, f"sport = :{config['port']}"],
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
