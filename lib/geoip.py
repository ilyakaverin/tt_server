"""Decode a single-category Xray GeoIPList, without protobuf dependencies."""
import argparse
import gzip
import ipaddress
from pathlib import Path

MAX_BYTES = 16 * 1024 * 1024
MAX_PREFIXES = 250_000


def varint(data, pos):
    value = 0
    for shift in range(0, 70, 7):
        if pos >= len(data):
            raise ValueError("truncated varint")
        byte = data[pos]
        pos += 1
        if shift == 63 and byte > 1:
            raise ValueError("varint overflow")
        value |= (byte & 127) << shift
        if byte < 128:
            return value, pos
    raise ValueError("varint overflow")


def fields(data):
    pos = 0
    while pos < len(data):
        tag, pos = varint(data, pos)
        number, wire = tag >> 3, tag & 7
        if not 1 <= number < (1 << 29):
            raise ValueError("invalid field number")
        value, pos = varint(data, pos)
        if wire == 2:
            if value > len(data) - pos:
                raise ValueError("truncated field")
            end = pos + value
            value = data[pos:end]
            pos = end
        elif wire != 0:
            raise ValueError("unsupported wire type")
        yield number, wire, value


def decode_cidr(data):
    values = {}
    for number, wire, value in fields(data):
        if (number, wire) not in ((1, 2), (2, 0)) or number in values:
            raise ValueError("unexpected or duplicate CIDR field")
        values[number] = value
    address = values.get(1, b"")
    prefix = values.get(2, 0)
    if len(address) not in (4, 16) or not 1 <= prefix <= len(address) * 8:
        raise ValueError("invalid address or prefix")
    return ipaddress.ip_network((ipaddress.ip_address(address), prefix), strict=True)


def decode(data, expected):
    if len(data) > MAX_BYTES:
        raise ValueError("oversized input")
    entries = iter(fields(data))
    entry = next(entries, None)
    if entry is None or entry[:2] != (1, 2) or next(entries, None) is not None:
        raise ValueError("expected exactly one GeoIP entry")
    code = None
    reverse_seen = False
    networks = []
    for number, wire, value in fields(entry[2]):
        if (number, wire) == (1, 2) and code is None:
            code = value.decode("ascii")
        elif (number, wire) == (2, 2):
            networks.append(decode_cidr(value))
            if len(networks) > MAX_PREFIXES:
                raise ValueError("too many prefixes")
        elif (number, wire) == (3, 0) and not reverse_seen:
            reverse_seen = True
            if value != 0:
                raise ValueError("reverse matching unsupported")
        else:
            raise ValueError("unexpected or duplicate GeoIP field")
    if code != expected or not networks:
        raise ValueError("unexpected category or empty list")
    return networks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--category", default="IN-RU")
    parser.add_argument("--family", type=int, choices=(4, 6), required=True)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        opener = gzip.open if args.input.suffix == ".gz" else open
        with opener(args.input, "rb") as stream:
            data = stream.read(MAX_BYTES + 1)
        networks = [n for n in decode(data, args.category) if n.version == args.family]
        if not networks:
            raise ValueError("empty requested address family")
        result = list(ipaddress.collapse_addresses(networks))
        if any(n.prefixlen == 0 for n in result):
            raise ValueError("merged default route")
    except (OSError, EOFError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")
    for net in result:
        print(net)


if __name__ == "__main__":
    main()
