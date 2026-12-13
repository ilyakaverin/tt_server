"""Validate the forwarding policy used by the pinned endpoint."""
from pathlib import Path
import tomllib


def checked_vpn(path=Path("/opt/trusttunnel/vpn.toml")):
    try:
        with path.open("rb") as stream:
            vpn = tomllib.load(stream)
    except (UnicodeError, tomllib.TOMLDecodeError):
        raise ValueError("Invalid vpn.toml syntax or encoding") from None

    # TrustTunnel 1.3.1 deserializes missing options as direct and false.
    if vpn.get("forward_protocol", {"direct": {}}) != {"direct": {}}:
        raise ValueError("vpn.toml requires direct forwarding ([forward_protocol.direct])")
    if vpn.get("allow_private_network_connections", False) is not False:
        raise ValueError("vpn.toml requires allow_private_network_connections = false")
    return vpn
