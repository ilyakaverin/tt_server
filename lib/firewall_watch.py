"""Check live filtering without modifying the ruleset."""
import json
import re
import subprocess
import sys
from pathlib import Path
from lib.nft_guard import check
from lib.caddy_endpoint import validate
from lib.endpoint_identity import UNIT, check_identity

CHECK_ERRORS = (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError)


def active_invocation():
    output = subprocess.check_output([
        "systemctl", "show", "--all", "--no-pager",
        "--property=InvocationID,ActiveState", UNIT,
    ], text=True, timeout=5)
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
    before = active_invocation()
    if before is None:
        print("FIREWALL CHECK SKIPPED: endpoint is not active")
        return
    config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
    uid = int(subprocess.check_output(["id", "-u", "trusttunnel"]))
    try:
        check_identity(uid)
        if config["port"] == 8443:
            validate()
        elif config["port"] != 443:
            raise ValueError("unsupported endpoint port")
        check(Path("/var/lib/tt-server/lists"), uid,
              config["interface"], config["addresses"], config["port"])
    except CHECK_ERRORS:
        if active_invocation() == before:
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
