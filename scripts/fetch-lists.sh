#!/bin/bash
# Build a candidate only; never modify active rules or last-good data.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ $# != 1 ]]; then echo "Usage: bash scripts/fetch-lists.sh NEW_OUTPUT_DIRECTORY" >&2; exit 2; fi
python3 - "$1" <<'PY'
import gzip
import hashlib
import ipaddress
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

sources = json.loads(Path("config/sources.json").read_text())
output = Path(sys.argv[1]).absolute()
if output.exists() or output.is_symlink():
    raise SystemExit("Output must not exist")
with tempfile.TemporaryDirectory(prefix=".tt-candidate-", dir=output.parent) as tmp:
    root = Path(tmp)
    def fetch(key, name, limit):
        url = sources[key]
        if not url.startswith("https://raw.githubusercontent.com/"):
            raise ValueError("unexpected source host")
        path = root / name
        subprocess.run(["curl", "--fail", "--silent", "--show-error",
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
    candidate = root / "candidate"
    candidate.mkdir(mode=0o700)
    for v in (4, 6):
        path = root / f"xtls{v}.txt"
        path.write_text("".join(f"{n}\n" for n in networks if n.version == v), encoding="ascii")
        result = merge(inputs[v] + [path], v)
        check_family(result, v)
        (candidate / f"ipv{v}.txt").write_text("".join(f"{n}\n" for n in result), encoding="ascii")
        print(f"IPv{v}: {len(result)} prefixes")
    # Reserve the destination exclusively; never replace an existing directory.
    output.mkdir(mode=0o700)
    try:
        for path in candidate.iterdir():
            os.rename(path, output / path.name)
    except BaseException:
        shutil.rmtree(output)
        raise
print(f"Candidate prepared: {output}")
PY
