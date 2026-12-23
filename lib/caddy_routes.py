"""Render a candidate Caddyfile to stdout without changing the running service."""
import os
from pathlib import Path
import re
import sys

TEMPLATE = Path(__file__).resolve().parents[1] / "templates/Caddyfile.l4.in"


def render(relay, vpn):
    for name in (relay, vpn):
        labels = name.split(".")
        if (len(name) > 253 or len(labels) < 2 or labels[-1].isdigit()
                or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                           for label in labels)):
            raise ValueError("Expected a lowercase ASCII DNS hostname")
    if relay == vpn:
        raise ValueError("Relay and VPN hostnames must differ")
    return TEMPLATE.read_text().replace("RELAY_HOST", relay).replace("VPN_HOST", vpn)


if __name__ == "__main__":
    try:
        sys.stdout.write(render(os.environ.get("TPROXY_HOSTNAME", ""),
                                os.environ.get("TT_VPN_HOSTNAME", "")))
    except ValueError as exc:
        sys.exit(str(exc))
