"""Check live filtering without modifying the ruleset."""
import json
import subprocess
import sys
from pathlib import Path
from lib.nft_guard import check
from lib.endpoint_identity import check_identity

def main():
    config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
    uid = int(subprocess.check_output(["id", "-u", "trusttunnel"]))
    check_identity(uid)
    check(Path("/var/lib/tt-server/lists"), uid,
          config["interface"], config["addresses"], config["port"])
    print("FIREWALL READY")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"FIREWALL CHECK FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
