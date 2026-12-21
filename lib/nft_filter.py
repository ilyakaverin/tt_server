"""Render experimental UID-scoped filter chains; no kernel changes."""
import argparse
import ipaddress
import re
from pathlib import Path
from lib.nft_render import render

MARK = "0x40000000"


def render_filter(directory, uid, interface, addresses, port=443):
    if not 1 <= uid < 4294967295 or not 1 <= port <= 65535:
        raise ValueError("invalid UID or port")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}", interface) or interface == "lo":
        raise ValueError("invalid ingress interface")
    ips = [ipaddress.ip_address(a) for a in addresses]
    if not ips or any(a.is_unspecified or a.is_multicast or a.is_loopback or getattr(a, "scope_id", None) for a in ips):
        raise ValueError("explicit unicast endpoint addresses required")
    lines = [render(directory).rstrip().removesuffix("}")]
    if port == 8443:
        # The public connection belongs to Caddy. Only local TCP replies
        # from the endpoint need an exception. Leave conntrack marks alone.
        reply = ('oifname "lo" ip saddr 127.0.0.1 ip daddr 127.0.0.1 '
                 'tcp sport 8443 ct direction reply')
    else:
        lines.extend(["    chain vpn_ingress {",
                      "        type filter hook input priority filter; policy accept;"])
        for addr in ips:
            family = "ip" if addr.version == 4 else "ip6"
            for proto in ("tcp", "udp"):
                lines.append(f'        iifname "{interface}" {family} daddr {addr} {proto} dport {port} ct direction original ct mark set ct mark | {MARK}')
        lines.append("    }")
        reply = f"ct direction reply ct mark & {MARK} == {MARK}"
    lines.extend(["    chain vpn_egress {",
                  "        type filter hook output priority filter; policy accept;",
                  f"        meta skuid {uid} {reply} counter accept",
                  f"        meta skuid {uid} ip daddr @blocked_v4 counter drop",
                  f"        meta skuid {uid} ip6 daddr @blocked_v6 counter drop",
                  "    }", "}"])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--uid", type=int, required=True)
    parser.add_argument("--interface", required=True)
    parser.add_argument("--address", action="append", required=True)
    parser.add_argument("--port", type=int, default=443)
    args = parser.parse_args()
    try:
        print(render_filter(args.snapshot, args.uid, args.interface, args.address, args.port), end="")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
