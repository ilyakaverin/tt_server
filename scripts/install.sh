#!/bin/bash
set -euo pipefail
umask 077
cd /opt/tt-server
sh scripts/preflight.sh
lock_path=$(sh scripts/lock-path.sh install)
exec 9>>"$lock_path"
flock -n 9
mode=standalone
if (( $# )); then
    if [[ $# != 1 || $1 != --caddy ]]; then echo "Unexpected install arguments" >&2; exit 1; fi
    mode=caddy
fi

check_fresh() {
    local p tables state
    for p in /opt/trusttunnel /etc/tt-server/firewall.json /var/lib/tt-server/lists/active /etc/systemd/system/trusttunnel.service; do
        if [[ -e "$p" || -L "$p" ]]; then echo "Existing installation: $p" >&2; exit 1; fi
    done
    state=$(systemctl show -p LoadState --value trusttunnel.service)
    if [[ $state != not-found ]]; then echo "Existing endpoint unit" >&2; exit 1; fi
    tables=$(nft list tables)
    if grep -Eq '^table inet tt_filter([[:space:]]|$)' <<<"$tables"; then
        echo "Existing inet tt_filter table. See docs/INSTALL_RECOVERY.md before retrying." >&2
        exit 1
    fi
}

check_caddy() {
    local pid port listeners line busy
    systemctl is-active --quiet caddy.service
    pid=$(systemctl show -p MainPID --value caddy.service)
    [[ $pid =~ ^[1-9][0-9]*$ ]] || { echo "Missing Caddy PID" >&2; exit 1; }
    for port in 80 443; do
        listeners=$(ss -H -ltnp "sport = :$port")
        while IFS= read -r line; do
            if [[ $line != *"pid=$pid,"* || $line == *'pid='*'pid='* ]]; then
                echo "Expected only caddy.service on TCP $port" >&2
                exit 1
            fi
        done <<<"$listeners"
    done
    busy=$(ss -H -ltn 'sport = :8443 or sport = :8444')
    if [[ -n $busy ]]; then echo "Required local TCP port occupied" >&2; exit 1; fi
}

check_ports() {
    local tcp udp
    if [[ $mode == caddy ]]; then
        check_caddy
        return
    fi
    tcp=$(ss -H -ltn 'sport = :80 or sport = :443')
    udp=$(ss -H -lun 'sport = :443')
    if [[ -n "$tcp" || -n "$udp" ]]; then echo "Required port occupied" >&2; exit 1; fi
}

check_fresh
check_ports
make deps
# Package operations can take time. Recheck before writing endpoint files.
check_fresh
check_ports
if [[ $mode == caddy ]]; then
    # The upstream success text suggests a standalone wizard and service.
    # Neither is appropriate on a host where Caddy owns the public sockets.
    bash scripts/install-endpoint.sh /opt/trusttunnel >/dev/null
    test -x /opt/trusttunnel/trusttunnel_endpoint
    echo 'CADDY STAGED: endpoint files only. VPN is not configured or started.'
    exit 0
fi
read -r -p 'Endpoint hostname (lowercase, use the same name in the wizard): ' domain
python3 -m lib.install_network "$domain"
sh scripts/prepare-storage.sh
echo "Wizard: use 0.0.0.0:443, only $domain and default certificate paths."
make install-trusttunnel
sh scripts/endpoint-user.sh
python3 - "$domain" <<'PY'
import json, sys, tomllib
from lib.install_network import verified_network
from lib.endpoint_config import checked_vpn
from pathlib import Path
root = Path("/opt/trusttunnel")
try:
    vpn = checked_vpn(root / "vpn.toml")
except ValueError as exc:
    raise SystemExit(str(exc)) from None
hosts = tomllib.loads((root / "hosts.toml").read_text())["main_hosts"]
if vpn["listen_address"] != "0.0.0.0:443" or len(hosts) != 1:
    raise SystemExit("Unsupported wizard layout")
host = hosts[0]
domain = sys.argv[1]
if host["hostname"] != domain:
    raise SystemExit("Wizard hostname differs from preflight. See docs/INSTALL_RECOVERY.md")
if (host["cert_chain_path"], host["private_key_path"]) != ("certs/cert.pem", "certs/key.pem"):
    raise SystemExit("Unsupported certificate layout")
interface, addresses = verified_network(domain)
with open("/etc/tt-server/firewall.json", "x") as f:
    json.dump(dict(interface=interface, addresses=addresses, port=443), f)
PY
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
systemctl enable --now tt-firewall-watch.timer tt-update.timer tt-cert-reconcile.timer certbot.timer
for attempt in {1..10}; do
    if make doctor; then break; fi
    if [[ "$attempt" == 10 ]]; then exit 1; fi
    sleep 1
done
systemctl enable trusttunnel.service
trap 'rm -rf -- "$work"' EXIT
echo 'INSTALL OK'
