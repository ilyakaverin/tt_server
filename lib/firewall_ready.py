"""Restore the verified snapshot before starting the endpoint."""
import argparse
import json
import subprocess
from pathlib import Path
from lib.caddy_endpoint import validate
from lib.endpoint_config import checked_vpn
from lib.nft_activate import activate
from lib.nft_guard import check

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initial")
    args = parser.parse_args()
    config = json.loads(Path("/etc/tt-server/firewall.json").read_text())
    uid = int(subprocess.check_output(["id", "-u", "trusttunnel"]))
    if uid <= 0:
        raise SystemExit("Expected non-root endpoint UID")
    if config["port"] == 8443:
        validate()
    elif config["port"] != 443 or checked_vpn().get("listen_address") != "0.0.0.0:443":
        raise SystemExit("Endpoint and firewall listener modes disagree")
    params = (Path("/var/lib/tt-server/lists"), uid,
              config["interface"], config["addresses"], config["port"])
    activate(*params, identifier=args.initial)
    check(*params)
    print("FIREWALL READY")

if __name__ == "__main__":
    main()
