"""Read verified snapshot metadata and live nftables counters."""
import fcntl
import json
import subprocess
import sys
from pathlib import Path
from lib.active_snapshot import active

def main():
    store = Path("/var/lib/tt-server/lists")
    with (store / ".lock").open("r") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        snapshot = active(store)
        counts = [sum(1 for line in (snapshot / name).read_text().splitlines() if line.strip()) for name in ("ipv4.txt", "ipv6.txt")]
        data = json.loads(subprocess.check_output(["nft", "-j", "list", "chain", "inet", "tt_filter", "vpn_egress"]))
        rows = []
        for item in data["nftables"]:
            rule = item.get("rule")
            if rule is None:
                continue
            expr = rule["expr"]
            counters = [e["counter"] for e in expr if "counter" in e]
            if len(counters) != 1:
                raise ValueError("unexpected counter layout")
            sets = [e["match"].get("right") for e in expr if "match" in e]
            if any(x == "@blocked_v4" for x in sets) and any("drop" in e for e in expr):
                label = "IPv4 dropped"
            elif any(x == "@blocked_v6" for x in sets) and any("drop" in e for e in expr):
                label = "IPv6 dropped"
            elif any("accept" in e for e in expr):
                label = "Reply accepted"
            else:
                raise ValueError("unexpected egress rule")
            rows.append((label, counters[0]))
        if sorted(label for label, _ in rows) != ["IPv4 dropped", "IPv6 dropped", "Reply accepted"]:
            raise ValueError("unexpected egress rules")
        print(f"Snapshot: {snapshot.name}")
        print(f"Snapshot IPv4 prefixes: {counts[0]}")
        print(f"Snapshot IPv6 prefixes: {counts[1]}")
        for label, counter in rows:
            print(f"{label}: {counter['packets']} packets, {counter['bytes']} bytes ({counter['bytes']/1048576:.2f} MiB)")
        print("Counters since last firewall recreation; not lifetime totals.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(f"STATS FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
