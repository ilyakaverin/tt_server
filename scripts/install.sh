#!/bin/bash
set -euo pipefail
umask 077
cd /opt/tt-server
sh scripts/preflight.sh
exec 9>/run/lock/tt-server-install.lock
flock -n 9
for p in /opt/trusttunnel /etc/tt-server/firewall.json /var/lib/tt-server/lists/active /etc/systemd/system/trusttunnel.service; do
    if [[ -e "$p" || -L "$p" ]]; then echo "Existing installation: $p" >&2; exit 1; fi
done
if [[ "$(systemctl show -p LoadState --value trusttunnel.service)" != not-found ]]; then echo "Existing endpoint unit" >&2; exit 1; fi
make deps
tcp=$(ss -H -ltn 'sport = :80 or sport = :443')
udp=$(ss -H -lun 'sport = :443')
if [[ -n "$tcp" || -n "$udp" ]]; then echo "Required port occupied" >&2; exit 1; fi
if nft list table inet tt_filter >/dev/null 2>&1; then exit 1; fi
sh scripts/prepare-storage.sh
echo 'Wizard: use 0.0.0.0:443, one main hostname and default certificate paths.'
make install-trusttunnel
sh scripts/endpoint-user.sh
domain=$(python3 - <<'PY'
import json, subprocess, tomllib, re
from pathlib import Path
root = Path("/opt/trusttunnel")
vpn = tomllib.loads((root / "vpn.toml").read_text())
hosts = tomllib.loads((root / "hosts.toml").read_text())["main_hosts"]
if vpn["listen_address"] != "0.0.0.0:443" or len(hosts) != 1:
    raise SystemExit("Unsupported wizard layout")
host = hosts[0]
domain = host["hostname"]
if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z0-9]+", domain):
    raise SystemExit("Invalid hostname")
if (host["cert_chain_path"], host["private_key_path"]) != ("certs/cert.pem", "certs/key.pem"):
    raise SystemExit("Unsupported certificate layout")
routes = json.loads(subprocess.check_output(["ip", "-j", "-4", "route", "show", "default"]))
interfaces = {r["dev"] for r in routes}
if len(interfaces) != 1:
    raise SystemExit("Expected one IPv4 default interface")
interface = interfaces.pop()
links = json.loads(subprocess.check_output(["ip", "-j", "addr", "show", "dev", interface]))
addresses = [a["local"] for link in links for a in link["addr_info"] if a["scope"] == "global"]
with open("/etc/tt-server/firewall.json", "x") as f:
    json.dump(dict(interface=interface, addresses=addresses, port=443), f)
print(domain)
PY
)
work=$(mktemp -d /var/cache/tt-server/install-XXXXXX)
trap 'rm -rf -- "$work"' EXIT
bash scripts/fetch-lists.sh "$work/candidate"
snapshot=$(python3 -m lib.snapshots "$work/candidate" /var/lib/tt-server/lists --initial)
sh scripts/firewall-ready.sh --initial "${snapshot##*/}"
certbot certonly --standalone --preferred-challenges http -d "$domain"
sh scripts/cert-deploy.sh
install -m 0755 scripts/cert-deploy.sh /etc/letsencrypt/renewal-hooks/deploy/tt-cert-deploy.sh
for unit in trusttunnel.service tt-firewall-watch.service tt-firewall-watch.timer tt-firewall-stop.service tt-update.service tt-update.timer tt-cert-reconcile.service tt-cert-reconcile.timer; do
    install -m 0644 "systemd/$unit" /etc/systemd/system/
done
systemctl daemon-reload
trap 'systemctl disable --now trusttunnel.service tt-firewall-watch.timer tt-update.timer tt-cert-reconcile.timer || :; rm -rf -- "$work"' EXIT
systemctl start trusttunnel.service
systemctl start tt-firewall-watch.timer
for attempt in {1..10}; do
    if make doctor; then break; fi
    if [[ "$attempt" == 10 ]]; then exit 1; fi
    sleep 1
done
systemctl enable trusttunnel.service tt-firewall-watch.timer
systemctl enable --now tt-update.timer tt-cert-reconcile.timer certbot.timer
trap 'rm -rf -- "$work"' EXIT
echo 'INSTALL OK'
