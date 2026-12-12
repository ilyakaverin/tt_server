"""Render nftables sets from validated CIDR files; never execute nft."""
import argparse
from pathlib import Path
from lib.networks import merge


def render(directory):
    networks = {v: merge([directory / f"ipv{v}.txt"], v) for v in (4, 6)}
    lines = ["table inet tt_filter {"]
    for v in (4, 6):
        lines.extend([f"    set blocked_v{v} {{",
                      f"        type ipv{v}_addr",
                      "        flags interval",
                      "        auto-merge",
                      "        elements = {"])
        items = networks[v]
        for i in range(0, len(items), 8):
            chunk = ", ".join(str(n) for n in items[i:i+8])
            lines.append("            " + chunk + ("," if i+8 < len(items) else ""))
        lines.extend(["        }", "    }"])
    lines.append("}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        print(render(args.snapshot), end="")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
