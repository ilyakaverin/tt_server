"""Offline adaptation checks for the pinned Caddy L4 binary."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from lib.caddy_routes import TEMPLATE, render


def check(binary):
    relay, vpn = "relay.test", "vpn.test"
    for bad in ("", relay, "*.test", "x.test\n}", "a..test", "127.0.0.1", "x.test:443"):
        try:
            render(relay, bad)
        except ValueError:
            continue
        raise AssertionError("accepted invalid hostname")
    with tempfile.TemporaryDirectory() as work:
        shutil.copy(TEMPLATE.with_name("caddy-http01.caddy"), work)
        Path(work, "Caddyfile").write_text(render(relay, vpn))
        config = subprocess.check_output(
            [binary, "adapt", "--config", "Caddyfile"], cwd=work,
            env=dict(os.environ, ACME_EMAIL="admin@example.test"))
    apps = json.loads(config)["apps"]
    front, = apps["layer4"]["servers"].values()
    assert front["listen"] == ["tcp/:443"]
    first, second, last = front["routes"]
    for route, name, port in ((first, relay, 8444), (second, vpn, 8443)):
        assert route["match"] == [{"tls": {"sni": [name]}}]
        handler, = route["handle"]
        assert handler["handler"] == "proxy"
        assert handler["upstreams"] == [{"dial": [f"127.0.0.1:{port}"]}]
        assert handler.get("proxy_protocol") == ("v2" if name == relay else None)
    assert last == {"handle": [{"handler": "close"}]}
    servers = {tuple(s["listen"]): s for s in apps["http"]["servers"].values()}
    assert set(servers) == {(":80",), ("127.0.0.1:8444",)}
    https = servers[("127.0.0.1:8444",)]
    assert https["protocols"] == ["h1", "h2"]
    assert https["read_header_timeout"] == 10_000_000_000
    assert https["read_timeout"] == 60_000_000_000
    proxy, tls = https["listener_wrappers"]
    assert proxy["wrapper"] == "proxy_protocol" and proxy["fallback_policy"] == "REQUIRE"
    assert tls["wrapper"] == "tls"
    assert https["routes"][0]["match"] == [{"host": [relay]}]
    print("PASS: shared TCP listener, SNI routes, relay-only PROXY v2 and loopback TLS")


if __name__ == "__main__":
    check(str(Path(sys.argv[1]).resolve()))
