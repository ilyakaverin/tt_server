"""Target VM checks for the installed endpoint and transient feed worker."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
import time

from lib.endpoint_identity import UNIT
from lib.fetch_lists import prepare


def invocation():
    output = subprocess.check_output([
        "systemctl", "show", "--all", "--no-pager",
        "--property=MainPID,InvocationID,ActiveState,NeedDaemonReload", UNIT,
    ], text=True, timeout=5)
    fields = dict(line.split("=", 1) for line in output.splitlines())
    pid = int(fields["MainPID"])
    if (fields["ActiveState"] != "active" or fields["NeedDaemonReload"] != "no"
            or pid <= 1 or not fields["InvocationID"].strip("0")):
        raise ValueError("expected an active endpoint with an up-to-date unit")
    return pid, fields["InvocationID"]


def process_limits(process):
    fields = dict(line.split(":", 1) for line in
                  (process / "status").read_text().splitlines() if ":" in line)
    if fields["NoNewPrivs"].strip() != "1" or fields["Seccomp"].strip() != "2":
        raise ValueError("expected NoNewPrivileges and seccomp filter mode")
    # Linux CAP_NET_BIND_SERVICE is bit 10. The endpoint may drop it.
    for key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"):
        if int(fields[key], 16) & ~(1 << 10):
            raise ValueError(f"unexpected capabilities in {key}")
    for line in (process / "limits").read_text().splitlines():
        if line.startswith("Max open files "):
            soft, hard = map(int, line.split()[3:5])
            if 0 < soft <= hard:
                return soft, hard
    raise ValueError("invalid or missing open file limits")


def observe(seconds):
    if Path("/etc/systemd/system", UNIT).read_bytes() != Path("systemd", UNIT).read_bytes():
        raise ValueError("installed endpoint unit differs from checkout")
    initial = invocation()
    subprocess.run(["make", "doctor"], check=True)
    process = Path("/proc", str(initial[0]))
    if (process / "ns/mnt").samefile("/proc/1/ns/mnt"):
        raise ValueError("endpoint shares the system manager mount namespace")
    soft, hard = process_limits(process)
    counts = []
    for second in range(seconds + 1):
        if second:
            time.sleep(1)
        counts.append(len(list((process / "fd").iterdir())))
    if invocation() != initial or process_limits(process) != (soft, hard):
        raise ValueError("endpoint invocation or limits changed during observation")
    print(f"Open files: soft={soft} hard={hard} sampled min={min(counts)} max={max(counts)}")


def check_feeds(cache=Path("/var/cache/tt-server")):
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        prepare(Path(tmp) / "candidate")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--feeds", action="store_true", help="also fetch a temporary candidate")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("run as root on a disposable installed VM")
    if not 1 <= args.seconds <= 3600:
        parser.error("choose 1 to 3600 seconds")
    observe(args.seconds)
    if args.feeds:
        check_feeds()
        print("Transient feed worker returned a validated candidate and cleanup completed")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"Runtime check failed: {error}") from None
