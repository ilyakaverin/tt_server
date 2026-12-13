"""Open a private runtime lock. Callers choose flock mode and wait policy."""
from pathlib import Path
import subprocess


def runtime_lock(name):
    helper = Path(__file__).resolve().parents[1] / "scripts/lock-path.sh"
    path = subprocess.check_output(["/bin/sh", str(helper), name], text=True).strip()
    return open(path, "a")
