"""Check live filtering without modifying the ruleset."""
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from lib.nft_guard import check
from lib.caddy_endpoint import validate
from lib.endpoint_identity import UNIT, check_identity

CHECK_ERRORS = (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError)


class SystemdReads:
    """One timeout retry shared by all systemctl reads in a watchdog cycle."""

    def __init__(self):
        self.retried = False
        # Reserve time for failure handling before the 15 s systemd deadline.
        self.deadline = time.monotonic() + 12

    def read(self, operation, *args):
        try:
            return operation(*args, timeout=self.remaining(5))
        except subprocess.TimeoutExpired:
            if self.retried:
                raise
            self.retried = True
            print("Watchdog: systemctl show timed out, retrying once", file=sys.stderr)
            return operation(*args, timeout=self.remaining(2))

    def remaining(self, limit):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("watchdog systemd read deadline expired")
        return min(limit, left)


def active_invocation(*, timeout):
    output = subprocess.check_output([
        "systemctl", "show", "--all", "--no-pager",
        "--property=InvocationID,ActiveState", UNIT,
    ], text=True, timeout=timeout)
    lines = output.splitlines()
    props = dict(line.split("=", 1) for line in lines)
    if len(lines) != 2 or props.keys() != {"InvocationID", "ActiveState"}:
        raise ValueError("unexpected endpoint properties")
    state = props["ActiveState"]
    invocation = props["InvocationID"]
    if state in {"inactive", "activating", "deactivating", "failed",
                 "reloading", "refreshing", "maintenance"}:
        # A stopped unit may have an empty InvocationID.
        return None
    if state != "active" or not re.fullmatch(r"[0-9a-f]{32}", invocation) or invocation == "0" * 32:
        raise ValueError("invalid endpoint state or invocation")
    return invocation


def main():
    reads = SystemdReads()
    before = reads.read(active_invocation)
    if before is None:
        print("FIREWALL CHECK SKIPPED: endpoint is not active")
        return
    config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
    uid = int(subprocess.check_output(["id", "-u", "trusttunnel"]))
    try:
        reads.read(check_identity, uid)
        if config["port"] == 8443:
            validate()
        elif config["port"] != 443:
            raise ValueError("unsupported endpoint port")
        check(Path("/var/lib/tt-server/lists"), uid,
              config["interface"], config["addresses"], config["port"])
    except CHECK_ERRORS:
        if reads.read(active_invocation) == before:
            raise
        print("FIREWALL CHECK SKIPPED: endpoint stopped or changed invocation")
        return
    print("FIREWALL READY")

if __name__ == "__main__":
    try:
        main()
    except CHECK_ERRORS as exc:
        print(f"FIREWALL CHECK FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
