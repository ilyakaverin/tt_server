#!/bin/bash
# Exercise the real Makefile and installer without touching host paths or services.
set -euo pipefail
cd "$(dirname "$0")/.."
if (( EUID == 0 )); then echo 'Run as an ordinary user' >&2; exit 1; fi
for scenario in success busy existing wizard mismatch firewall certbot start timers unhealthy; do
    echo "Install flow: $scenario"
    unshare -Urmn --propagation private env -i PATH=/usr/bin:/bin CASE="$scenario" bash -eu -o pipefail <<'NS'
for dir in /run /var /etc /opt /tmp; do mount -t tmpfs tmpfs "$dir"; done
echo 'root:x:0:0:root:/root:/bin/sh' >/etc/passwd
echo 'root:x:0:' >/etc/group
mkdir -p /run/bin /etc/systemd/system /etc/letsencrypt/renewal-hooks/deploy /opt/tt-server/{lib,scripts}
cp -r Makefile systemd /opt/tt-server/
cp scripts/{install,lock-path,prepare-storage}.sh /opt/tt-server/scripts/
cp lib/{__init__,endpoint_config}.py /opt/tt-server/lib/
cd /opt/tt-server

cat >/run/bin/stub <<'SH'
#!/bin/bash
set -eu
name=${0##*/}
echo "$name $*" >>/run/events
case "$name:$1" in
    systemctl:show) echo not-found ;;
    systemctl:enable) if [[ $2 == --now && $CASE == timers ]]; then exit 1; fi ;;
    systemctl:start) [[ $CASE != start ]] ;;
    systemctl:disable|systemctl:daemon-reload) ;;
    ss:*) if [[ $CASE == busy && $2 == -lun ]]; then echo occupied; fi ;;
    nft:list) echo 'table inet host'
        if [[ $CASE == existing ]]; then echo 'table inet tt_filter'; fi ;;
    certbot:certonly) [[ $CASE != certbot ]] ;;
    sleep:1) ;;
    *) exit 99 ;;
esac
SH
chmod +x /run/bin/stub
export PATH=/run/bin:$PATH
for cmd in systemctl ss nft certbot sleep; do ln -s stub "/run/bin/$cmd"; done
for step in preflight dependencies endpoint-user fetch-lists firewall-ready cert-deploy; do
    echo 'echo "${0##*/} $*" >>/run/events' >"scripts/$step.sh"
done
echo 'test "$CASE" != firewall' >>scripts/firewall-ready.sh
cat >scripts/install-endpoint.sh <<'SH'
set -eu
mkdir "$1"
cat >"$1/trusttunnel_endpoint" <<'WIZARD'
#!/bin/bash
set -eu
test "$1" = --setup-wizard
echo wizard >>/run/events
test "$CASE" != wizard
host=vpn.example
if [[ $CASE == mismatch ]]; then host=other.example; fi
echo 'listen_address = "0.0.0.0:443"' >vpn.toml
cat >hosts.toml <<TOML
[[main_hosts]]
hostname = "$host"
cert_chain_path = "certs/cert.pem"
private_key_path = "certs/key.pem"
TOML
WIZARD
chmod +x "$1/trusttunnel_endpoint"
SH
cat >lib/install_network.py <<'PY'
def verified_network(domain):
    assert domain == "vpn.example"
    return "eth0", ["192.0.2.1"]
PY
echo 'print("/var/lib/tt-server/lists/sample")' >lib/snapshots.py
cat >lib/doctor.py <<'PY'
import os
from pathlib import Path
events = Path("/run/events")
with events.open("a") as stream:
    print("doctor", file=stream)
if os.environ["CASE"] == "unhealthy" or events.read_text().count("doctor") == 1:
    raise SystemExit(1)
print("DOCTOR OK")
PY

trap 'cat /run/events /run/output >&2' ERR
result=0
make install <<<vpn.example >/run/output 2>&1 || result=$?
timers='tt-firewall-watch.timer tt-update.timer tt-cert-reconcile.timer'
if compgen -G "/var/cache/tt-server/install-*" >/dev/null; then exit 1; fi
if [[ $CASE == success ]]; then
    test "$result" = 0
    grep -Fxq 'DOCTOR OK' /run/output
    grep -Fxq 'INSTALL OK' /run/output
    test "$(stat -c %a /etc/tt-server/firewall.json)" = 600
    for unit in systemd/*.{service,timer}; do cmp "$unit" "/etc/systemd/system/${unit##*/}"; done
    test -x /etc/letsencrypt/renewal-hooks/deploy/tt-cert-deploy.sh
    grep -E '^(wizard|firewall-ready|certbot|cert-deploy|systemctl (start|enable|disable|daemon-reload)|doctor)' /run/events |
        sed 's/ *$//' | diff -u - <(cat <<EXPECTED
wizard
firewall-ready.sh --initial sample
certbot certonly --standalone --preferred-challenges http -d vpn.example
cert-deploy.sh
systemctl daemon-reload
systemctl start trusttunnel.service
systemctl enable --now $timers certbot.timer
doctor
doctor
systemctl enable trusttunnel.service
EXPECTED
)
    if make install <<<vpn.example >/run/output 2>&1; then exit 1; fi
    grep -Fq 'Existing installation: /opt/trusttunnel' /run/output
    test "$(grep -cx wizard /run/events)" = 1
else
    test "$result" != 0
    if grep -Fxq 'INSTALL OK' /run/output || grep -Fxq 'systemctl enable trusttunnel.service' /run/events; then exit 1; fi
    case "$CASE" in
        busy) grep -Fq 'Required port occupied' /run/output ;;
        existing) grep -Fq 'Existing inet tt_filter' /run/output ;;
        wizard) grep -Fxq wizard /run/events; test ! -f /etc/tt-server/firewall.json ;;
        mismatch) grep -Fq 'Wizard hostname differs' /run/output ;;
        firewall) grep -Fxq 'firewall-ready.sh --initial sample' /run/events
            if grep -q '^certbot ' /run/events; then exit 1; fi ;;
        certbot) grep -q '^certbot certonly' /run/events ;;
        start|timers|unhealthy)
            grep -Fxq "systemctl start trusttunnel.service" /run/events
            grep -Fxq "systemctl disable --now trusttunnel.service $timers" /run/events
            if [[ $CASE != start ]]; then grep -Fxq "systemctl enable --now $timers certbot.timer" /run/events; fi
            count=$(grep -cx doctor /run/events || true)
            if [[ $CASE == unhealthy ]]; then test "$count" = 10; else test "$count" = 0; fi ;;
    esac
    case "$CASE" in
        start|timers|unhealthy) ;;
        *) if grep -q '^systemctl start ' /run/events; then exit 1; fi ;;
    esac
fi
NS
done
