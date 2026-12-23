"""Generate and validate the local HTTP/2 endpoint. Never log client data."""
import getpass
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tomllib
import warnings

from lib.endpoint_config import checked_vpn
from lib.install_network import verified_network

ROOT = Path("/opt/trusttunnel")
ADDRESS = "127.0.0.1:8443"


def valid_field(value):
    return isinstance(value, str) and bool(value.strip()) and value.isprintable()


def check_client(username, password):
    if not valid_field(username) or ":" in username or not valid_field(password):
        raise ValueError("Invalid or missing endpoint credentials")


def validate(root=ROOT):
    for name in ("vpn.toml", "credentials.toml"):
        info = (root / name).lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.geteuid() or info.st_mode & 0o027):
            raise ValueError("Unsafe endpoint configuration file")
    vpn = checked_vpn(root / "vpn.toml")
    if (vpn.get("listen_address") != ADDRESS
            or vpn.get("listen_protocols") != {"http2": {}}
            or vpn.get("credentials_file") != "credentials.toml"):
        raise ValueError("Expected authenticated loopback HTTP/2 endpoint")
    try:
        with (root / "credentials.toml").open("rb") as stream:
            clients = tomllib.load(stream).get("client")
    except (UnicodeError, tomllib.TOMLDecodeError):
        raise ValueError("Invalid credentials file") from None
    if not isinstance(clients, list) or not clients:
        raise ValueError("At least one client required")
    for client in clients:
        if not isinstance(client, dict):
            raise ValueError("Invalid client entry")
        check_client(client.get("username"), client.get("password"))


def create(root, domain, username, password):
    check_client(username, password)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o022:
        raise ValueError("Unsafe endpoint directory")
    files = {
        "vpn.toml": f'listen_address = "{ADDRESS}"\ncredentials_file = "credentials.toml"\n'
                    'allow_private_network_connections = false\n[listen_protocols.http2]\n',
        "hosts.toml": f'[[main_hosts]]\nhostname = {json.dumps(domain)}\n'
                      'cert_chain_path = "certs/cert.pem"\nprivate_key_path = "certs/key.pem"\n',
        "credentials.toml": f'[[client]]\nusername = {json.dumps(username, ensure_ascii=False)}\n'
                            f'password = {json.dumps(password, ensure_ascii=False)}\n',
    }
    (root / "certs").mkdir(mode=0o700)
    for name, text in files.items():
        fd = os.open(root / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
    validate(root)


def stage():
    domain = input("VPN hostname: ")
    interface, addresses = verified_network(domain)
    username = input("VPN username: ")
    if sys.stdin.isatty():
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("VPN password: ")
            if password != getpass.getpass("Repeat password: "):
                raise ValueError("Passwords differ")
    else:
        password = input()
    check_client(username, password)
    subprocess.run(["bash", "scripts/install-endpoint.sh", str(ROOT)], check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    create(ROOT, domain, username, password)
    subprocess.run(["sh", "scripts/prepare-storage.sh"], check=True)
    with Path("/etc/tt-server/firewall.json").open("x", encoding="utf-8") as stream:
        json.dump(dict(interface=interface, addresses=addresses, port=8443), stream)


if __name__ == "__main__":
    try:
        stage()
    except (ValueError, EOFError, OSError, getpass.GetPassWarning, subprocess.SubprocessError):
        sys.exit("Caddy endpoint staging failed. Check hostname, credentials and installation state.")
