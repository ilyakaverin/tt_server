"""Check the single-host network layout during installation and diagnostics."""
import ipaddress
import json
import re
import socket
import subprocess
import sys


def default_network():
    routes = json.loads(subprocess.check_output(["ip", "-j", "-4", "route", "show", "default"]))
    interfaces = {route["dev"] for route in routes}
    if len(interfaces) != 1:
        raise ValueError("Expected one IPv4 default interface")
    interface = interfaces.pop()
    links = json.loads(subprocess.check_output(["ip", "-j", "addr", "show", "dev", interface]))
    addresses = [a["local"] for link in links for a in link["addr_info"] if a["scope"] == "global"]
    return interface, addresses


def check_network(config):
    interface, addresses = default_network()
    if interface != config["interface"]:
        raise ValueError("Default interface changed since firewall.json was written")
    current = {ipaddress.ip_address(a) for a in addresses}
    recorded = {ipaddress.ip_address(a) for a in config["addresses"]}
    if not any(ip.version == 4 for ip in current):
        raise ValueError("No global-scope IPv4 address on default interface")
    changes = []
    for version in (4, 6):
        added = sum(ip.version == version for ip in current - recorded)
        removed = sum(ip.version == version for ip in recorded - current)
        if added or removed:
            changes.append(f"IPv{version} added {added}, removed {removed}")
    if changes:
        raise ValueError("Address drift from firewall.json: " + ", ".join(changes))


def check_domain(domain, addresses):
    labels = domain.split(".")
    if (len(domain) > 253 or len(labels) < 2 or labels[-1].isdigit()
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                   for label in labels)):
        raise ValueError("Enter a lowercase DNS hostname without a trailing dot")
    local = {ip for ip in addresses if ipaddress.ip_address(ip).version == 4}
    answers = socket.getaddrinfo(domain + ".", None, socket.AF_INET, socket.SOCK_STREAM)
    resolved = {answer[4][0] for answer in answers}
    if not resolved or not resolved <= local:
        raise ValueError("All resolved IPv4 addresses must belong to the default interface")


def verified_network(domain):
    interface, addresses = default_network()
    check_domain(domain, addresses)
    return interface, addresses


if __name__ == "__main__":
    try:
        verified_network(sys.argv[1])
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"Endpoint network check failed: {exc}")
