"""Check the loaded systemd unit and the UIDs covered by the output filter."""
from pathlib import Path
import subprocess

UNIT = "trusttunnel.service"
CGROUP = "/system.slice/" + UNIT
GATE = "/bin/sh /opt/tt-server/scripts/firewall-ready.sh"


def check_identity(uid, *, cgroups=Path("/sys/fs/cgroup"), proc=Path("/proc"), timeout=5):
    if uid <= 0:
        raise ValueError("expected a non-root trusttunnel UID")
    output = subprocess.check_output([
        "systemctl", "show", "--all", "--no-pager",
        "--property=User,FragmentPath,DropInPaths,ExecStartPre,MainPID,ControlGroup",
        UNIT,
    ], text=True, timeout=timeout)
    props = {}
    for line in output.splitlines():
        key, value = line.split("=", 1)
        if key in props:
            raise ValueError(f"duplicate systemd property for {UNIT}")
        props[key] = value
    expected = {
        "User": "trusttunnel",
        "FragmentPath": "/etc/systemd/system/" + UNIT,
        "DropInPaths": "",
        "ControlGroup": CGROUP,
    }
    for key, value in expected.items():
        if props.get(key) != value:
            raise ValueError(f"unexpected {key} for {UNIT}")
    # systemctl includes variable timestamps and exit status after the command.
    gate = props.get("ExecStartPre", "")
    fields = gate.strip("{} ").split(" ; ")
    if (gate.count("argv[]=") != 1 or "path=/bin/sh" not in fields
            or f"argv[]={GATE}" not in fields or "ignore_errors=no" not in fields):
        raise ValueError("unexpected firewall startup gate")

    group = cgroups / CGROUP.lstrip("/")
    pids = set((group / "cgroup.procs").read_text().split())
    if props.get("MainPID") not in pids:
        raise ValueError("MainPID missing from endpoint cgroup")
    # The project does not delegate its cgroup. Reject uninspected subgroups.
    if any(entry.is_dir() for entry in group.iterdir()):
        raise ValueError("unexpected endpoint child cgroup")
    for pid in pids:
        if not pid.isdecimal() or int(pid) <= 0:
            raise ValueError("invalid endpoint PID")
        status = (proc / pid / "status").read_text(errors="replace")
        rows = [line.split()[1:] for line in status.splitlines() if line.startswith("Uid:")]
        if rows != [[str(uid)] * 4]:
            raise ValueError(f"unexpected process UID for endpoint PID {pid}")
