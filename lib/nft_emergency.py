"""Render an emergency UID isolation table without executing nftables."""
import argparse


def render_emergency(uid):
    if type(uid) is not int or not 1 <= uid < 4294967295:
        raise ValueError("invalid service UID")
    return (
        "table inet tt_emergency {\n"
        "    chain isolate {\n"
        "        type filter hook output priority -150; policy accept;\n"
        f"        meta skuid {uid} counter drop\n"
        "    }\n"
        "}\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uid", type=int, required=True)
    args = parser.parse_args()
    try:
        print(render_emergency(args.uid), end="")
    except ValueError as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
