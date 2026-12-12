"""Strict text CIDR normalization. DAT decoding is a separate stage."""
import argparse
import ipaddress
from pathlib import Path

MAX_BYTES = 16 * 1024 * 1024
MAX_PREFIXES = 250_000


def read_networks(path, version):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"{path}: input too large")
    result = []
    for number, line in enumerate(raw.decode("ascii").splitlines(), 1):
        line = line.partition("#")[0].strip()
        if not line:
            continue
        try:
            if "/" not in line:
                raise ValueError("CIDR prefix required")
            net = ipaddress.ip_network(line, strict=True)
            if net.version != version or net.prefixlen == 0:
                raise ValueError("wrong address family or default route")
            result.append(net)
            if len(result) > MAX_PREFIXES:
                raise ValueError("too many prefixes")
        except ValueError as exc:
            raise ValueError(f"{path}:{number}: {exc}") from exc
    if not result:
        raise ValueError(f"{path}: empty input")
    return result


def merge(paths, version):
    if not paths:
        raise ValueError("no inputs")
    networks = []
    for path in paths:
        networks.extend(read_networks(path, version))
        if len(networks) > MAX_PREFIXES:
            raise ValueError("too many combined prefixes")
    result = list(ipaddress.collapse_addresses(networks))
    if any(net.prefixlen == 0 for net in result):
        raise ValueError("merged default route")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", type=int, choices=(4, 6), required=True)
    parser.add_argument("inputs", nargs="+")
    args = parser.parse_args()
    try:
        result = merge(args.inputs, args.family)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")
    for net in result:
        print(net)


if __name__ == "__main__":
    main()
