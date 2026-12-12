"""Check live filtering without modifying the ruleset."""
import json
import subprocess
from pathlib import Path
from lib.nft_guard import check

def main():
    config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
    uid = int(subprocess.check_output(["id", "-u", "trusttunnel"]))
    check(Path("/var/lib/tt-server/lists"), uid,
          config["interface"], config["addresses"], config["port"])
    print("FIREWALL READY")

if __name__ == "__main__":
    main()
