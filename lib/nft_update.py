"""Render a single nftables set replacement transaction."""
import argparse
from pathlib import Path
from lib.networks import merge


def render_update(directory):
    networks = {v: merge([directory / f"ipv{v}.txt"], v) for v in (4, 6)}
    lines = [f"flush set inet tt_filter blocked_v{v}" for v in (4, 6)]
    for v in (4, 6):
        lines.append(f"add element inet tt_filter blocked_v{v} {{")
        items = networks[v]
        for i in range(0, len(items), 8):
            lines.append("    " + ", ".join(str(n) for n in items[i:i+8])
                         + ("," if i+8 < len(items) else ""))
        lines.append("}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        print(render_update(args.snapshot), end="")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
