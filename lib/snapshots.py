"""Validate and stage durable snapshots; activation is deliberately separate."""
import argparse
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import tempfile

from lib.networks import merge
from lib.feed_policy import check_family, host_addresses


def load(directory):
    return {v: merge([directory / f"ipv{v}.txt"], v) for v in (4, 6)}


def coverage(networks):
    return sum(n.num_addresses for n in networks)


def overlap(a, b):
    i = j = total = 0
    while i < len(a) and j < len(b):
        x, y = a[i], b[j]
        lo = max(int(x.network_address), int(y.network_address))
        hi = min(int(x.broadcast_address), int(y.broadcast_address))
        total += max(0, hi - lo + 1)
        if int(x.broadcast_address) <= int(y.broadcast_address):
            i += 1
        else:
            j += 1
    return total


def validate(candidate, previous):
    for v in (4, 6):
        new, old = candidate[v], previous[v]
        old_size, new_size = coverage(old), coverage(new)
        common = overlap(old, new)
        if (old_size - common) * 4 > old_size or (new_size - common) * 4 > old_size:
            raise ValueError(f"IPv{v}: coverage change exceeds 25% of previous coverage")
        if not len(old) <= 2 * len(new) or len(new) > 2 * len(old):
            raise ValueError(f"IPv{v}: prefix count changed by more than factor two")


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_file(path, data):
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def stage(candidate, store, baseline=None, *, configured=()):
    """Both production entry points validate exactly the data they publish."""
    protected = host_addresses(configured)
    networks = load(candidate)
    for version in (4, 6):
        check_family(networks[version], version, protected)
    return _store(networks, store, baseline)


def _store(networks, store, baseline):
    """Return immutable-by-convention snapshot path; never activate it."""
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (store / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if baseline is not None:
            validate(networks, load(baseline))
        payloads = {f"ipv{v}.txt": "".join(f"{n}\n" for n in networks[v]).encode("ascii") for v in (4, 6)}
        manifest = {name: hashlib.sha256(data).hexdigest() for name, data in payloads.items()}
        encoded = (json.dumps(manifest, sort_keys=True) + "\n").encode("ascii")
        target = store / hashlib.sha256(encoded).hexdigest()
        if target.exists():
            if target.is_symlink() or (target / "manifest.json").read_bytes() != encoded or any((target / name).read_bytes() != data for name, data in payloads.items()):
                raise ValueError("existing snapshot is corrupt")
            return target
        with tempfile.TemporaryDirectory(prefix=".stage-", dir=store) as tmp:
            directory = Path(tmp) / "snapshot"
            directory.mkdir(mode=0o700)
            for name, data in payloads.items():
                write_file(directory / name, data)
            write_file(directory / "manifest.json", encoded)
            sync_dir(directory)
            os.rename(directory, target)
            sync_dir(store)
        return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("store", type=Path)
    parser.add_argument("--config", type=Path, default=Path("/etc/tt-server/firewall.json"))
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--baseline", type=Path)
    group.add_argument("--initial", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        configured = json.loads(args.config.read_text())["addresses"]
        print(stage(args.candidate, args.store, args.baseline, configured=configured))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
