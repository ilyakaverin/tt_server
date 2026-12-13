"""Compare live firewall with an independently rendered reference."""
import argparse
import fcntl
import json
import subprocess
from pathlib import Path
from lib.active_snapshot import active
from lib.nft_filter import render_filter


def canonical(raw):
    def clean(value):
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items()
                    if k not in ("handle", "packets", "bytes")}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return value
    return [clean(x) for x in json.loads(raw)["nftables"]
            if "metainfo" not in x]


def check(store, uid, interface, addresses, port=443):
    with (store / ".lock").open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        rules = render_filter(active(store), uid, interface, addresses, port)
        command = ["nft", "-j", "list", "table", "inet", "tt_filter"]
        live = subprocess.check_output(command)
        reference = subprocess.check_output(
            ["unshare", "--net", "--", "sh", "-ec",
             'nft -f -; exec nft -j list table inet tt_filter'],
            input=rules.encode())
        if canonical(live) != canonical(reference):
            raise ValueError("live firewall differs from verified snapshot")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("store", type=Path)
    parser.add_argument("--uid", type=int, required=True)
    parser.add_argument("--interface", required=True)
    parser.add_argument("--address", action="append", required=True)
    parser.add_argument("--port", type=int, default=443)
    args = parser.parse_args()
    try:
        check(args.store, args.uid, args.interface, args.address, args.port)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"firewall check failed: {exc}\n")
    print("FIREWALL READY")


if __name__ == "__main__":
    main()
