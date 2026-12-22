"""Prepare and probe the VPN's HTTP-01 webroot without changing Caddy."""
import http.client
import json
import os
from pathlib import Path
import secrets
import stat
import sys
import subprocess

from lib.cert_deploy import managed_lineage
from lib.install_network import verified_network

ROOT = Path("/srv/tt-acme")
CHALLENGE = "/.well-known/acme-challenge/"


def prepare(root=ROOT):
    directory = root
    for part in ("", ".well-known", "acme-challenge"):
        directory = directory / part
        try:
            directory.mkdir(mode=0o755)
        except FileExistsError:
            pass
        else:
            directory.chmod(0o755)
        info = directory.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o022 or not info.st_mode & stat.S_IXOTH):
            raise ValueError("Unsafe HTTP-01 directory")
    return directory


def probe(domain, directory):
    token = secrets.token_urlsafe(32)
    value = secrets.token_hex(32).encode("ascii")
    path = directory / token
    stream = path.open("xb")
    try:
        with stream:
            stream.write(value)
            os.fchmod(stream.fileno(), 0o644)
        conn = http.client.HTTPConnection("127.0.0.1", 80, timeout=4)
        try:
            conn.request("GET", CHALLENGE + token, headers={"Host": domain})
            response = conn.getresponse()
            if response.status != 200 or response.read(len(value) + 1) != value:
                raise ValueError("VPN HTTP-01 route did not serve the probe")
        finally:
            conn.close()
    finally:
        path.unlink()


def certbot_args(domain):
    return ["certbot", "certonly", "--webroot", "--webroot-path", str(ROOT),
            "--preferred-challenges", "http", "--cert-name", domain, "-d", domain]


def main():
    if os.geteuid() != 0:
        raise ValueError("root required")
    if json.loads(Path("/etc/tt-server/firewall.json").read_text())["port"] != 8443:
        raise ValueError("Caddy mode required")
    domain = managed_lineage(Path("/opt/trusttunnel")).name
    verified_network(domain)
    probe(domain, prepare())
    print("Local HTTP-01 route verified. External reachability is untested.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError,
            http.client.HTTPException):
        sys.exit("HTTP-01 probe failed. Check Caddy import, host DNS and webroot permissions.")
