"""Admission policy for normalized destination feeds, independent of stored snapshots."""
import ipaddress
import json
import subprocess
from bisect import bisect_right

# Conservative exclusions from the IANA special-purpose registries. Checking
# overlap also catches a public-looking supernet containing a reserved island.
EXCLUDED = {
    4: ("0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8",
        "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24",
        "192.31.196.0/24", "192.52.193.0/24", "192.88.99.0/24", "192.168.0.0/16",
        "192.175.48.0/24", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24",
        "224.0.0.0/3"),
    6: ("2001::/23", "2001:db8::/32", "2002::/16", "2620:4f:8000::/48", "3fff::/20"),
}
UNICAST6 = ipaddress.ip_network("2000::/3")
MIN_LENGTH = {4: 12, 6: 28}
# Lower and upper bounds in addresses. IPv6 units are multiples of a /32.
COVERAGE = {4: (1 << 24, 1 << 27), 6: (2048 << 96, 65536 << 96)}


def host_addresses(configured):
    links = json.loads(subprocess.check_output(["ip", "-j", "addr", "show"], timeout=5))
    live = {a["local"] for link in links for a in link["addr_info"]}
    if not live:
        raise ValueError("no local interface addresses")
    return {ipaddress.ip_address(a) for a in live.union(configured)}


def check_family(networks, version, protected=()):
    """Input is the sorted, collapsed union of text and binary sources."""
    excluded = [ipaddress.ip_network(cidr) for cidr in EXCLUDED[version]]
    excluded.extend(ipaddress.ip_network(ip) for ip in protected if ip.version == version)
    ranges = sorted(ipaddress.collapse_addresses(excluded))
    starts = [int(net.network_address) for net in ranges]
    for net in networks:
        if net.version != version or net.prefixlen < MIN_LENGTH[version]:
            raise ValueError(f"wrong family or overly broad prefix: {net}")
        if version == 6 and not net.subnet_of(UNICAST6):
            raise ValueError(f"outside global IPv6 unicast: {net}")
        index = bisect_right(starts, int(net.broadcast_address)) - 1
        if index >= 0 and ranges[index].overlaps(net):
            raise ValueError(f"special-purpose or local address overlap: {net}")
        if not net.is_global or net.is_multicast:
            raise ValueError(f"non-global prefix: {net}")
    if not 2000 <= len(networks) <= 50000:
        raise ValueError(f"IPv{version} prefix count outside 2000..50000")
    low, high = COVERAGE[version]
    if not low <= sum(net.num_addresses for net in networks) <= high:
        raise ValueError(f"IPv{version} coverage outside absolute bounds")
