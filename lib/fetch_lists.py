"""Fetch external feeds without root and publish bounded normalized candidates."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from lib.geoip import decode, MAX_BYTES
from lib.networks import merge
from lib.feed_policy import check_family


MAX_OUTPUT = 4 * 1024 * 1024


def download(root):
    sources = json.loads(Path("config/sources.json").read_text())

    def fetch(key, name, limit):
        url = sources[key]
        if not url.startswith("https://raw.githubusercontent.com/"):
            raise ValueError("unexpected source host")
        path = root / name
        subprocess.run(["curl", "-q", "--fail", "--silent", "--show-error",
                        "--proto", "=https", "--connect-timeout", "15",
                        "--max-time", "120", "--retry", "3",
                        "--max-filesize", str(limit), "--output", str(path),
                        "--", url], check=True)
        if not 0 < path.stat().st_size <= limit:
            raise ValueError("invalid download size")
        return path

    inputs = {v: [fetch(f"country{v}", f"country{v}.txt", MAX_BYTES),
                  fetch(f"geo{v}", f"geo{v}.txt", MAX_BYTES)] for v in (4, 6)}
    archive = fetch("xtls", "in-ru.dat.gz", MAX_BYTES)
    checksum = fetch("xtls_checksum", "checksum.txt", 4096)
    match = re.fullmatch(r"([0-9a-fA-F]{64})[ \t]+\*?in-ru\.dat\.gz\s*", checksum.read_text("ascii"))
    if not match or hashlib.sha256(archive.read_bytes()).hexdigest() != match[1].lower():
        raise ValueError("XTLS checksum mismatch")
    with gzip.open(archive, "rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    networks = decode(data, "IN-RU")
    payloads = []
    for v in (4, 6):
        path = root / f"xtls{v}.txt"
        path.write_text("".join(f"{n}\n" for n in networks if n.version == v), encoding="ascii")
        result = merge(inputs[v] + [path], v)
        check_family(result, v)
        payloads.append("".join(f"{n}\n" for n in result).encode("ascii"))
    return b"\0".join(payloads)


def worker():
    if os.geteuid() == 0:
        raise ValueError("refusing to fetch feeds as root")
    with tempfile.TemporaryDirectory(prefix="tt-feeds-") as tmp:
        return download(Path(tmp))


def collect():
    if os.geteuid() != 0:
        return worker()
    command = [
        "systemd-run", "--quiet", "--wait", "--pipe", "--collect",
        "--property=DynamicUser=yes", "--property=PrivateTmp=yes",
        "--property=NoNewPrivileges=yes", "--property=ProtectSystem=strict",
        "--property=ProtectHome=yes", "--property=RuntimeMaxSec=25min",
        "--working-directory=" + str(Path.cwd()),
        "/usr/bin/python3", "-B", "-m", "lib.fetch_lists", "--worker",
    ]
    with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE) as proc:
        data = proc.stdout.read(MAX_OUTPUT + 1)
        if len(data) > MAX_OUTPUT:
            proc.kill()
            raise ValueError("oversized feed output")
        if proc.wait() != 0:
            raise ValueError("unprivileged feed worker failed")
    return data


def prepare(output):
    if os.path.lexists(output):
        raise ValueError("output must not exist")
    data = collect()
    if len(data) > MAX_OUTPUT or data.count(b"\0") != 1:
        raise ValueError("invalid feed output")
    output.mkdir(mode=0o700)
    try:
        for version, payload in zip((4, 6), data.split(b"\0")):
            path = output / f"ipv{version}.txt"
            path.write_bytes(payload)
            networks = merge([path], version)
            check_family(networks, version)
            print(f"IPv{version}: {len(networks)} prefixes")
    except BaseException:
        shutil.rmtree(output)
        raise
    print(f"Candidate prepared: {output}")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        if sys.argv[1:] == ["--worker"]:
            sys.stdout.buffer.write(worker())
        else:
            prepare(Path(sys.argv[1]).absolute())
    except (OSError, EOFError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"Feed preparation failed: {exc}")
