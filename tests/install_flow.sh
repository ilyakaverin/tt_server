#!/bin/bash
# Exercise the real Makefile and installer without touching host paths or services.
set -euo pipefail
cd "$(dirname "$0")/.."
if (( EUID == 0 )); then echo 'Run as an ordinary user' >&2; exit 1; fi
for scenario in success busy busy-tcp existing download invalid firewall certbot deploy start timers unhealthy \
    caddy caddy-busy caddy-other caddy-missing caddy-shared caddy-inactive \
    caddy-race caddy-existing caddy-table caddy-ss-error caddy-no-pid caddy-unit-race; do
    echo "Install flow: $scenario"
    unshare -Urmn --propagation private env -i PATH=/usr/bin:/bin CASE="$scenario" bash -eu -o pipefail <<'NS'
for dir in /run /var /etc /opt /tmp; do mount -t tmpfs tmpfs "$dir"; done
echo 'root:x:0:0:root:/root:/bin/sh' >/etc/passwd
echo 'root:x:0:' >/etc/group
mkdir -p /run/bin /etc/systemd/system /etc/letsencrypt/renewal-hooks/deploy /opt/tt-server/{lib,scripts}
cp -r Makefile systemd /opt/tt-server/
cp scripts/{install,lock-path,prepare-storage}.sh /opt/tt-server/scripts/
cp lib/{__init__,endpoint_config,caddy_endpoint}.py /opt/tt-server/lib/
cd /opt/tt-server

cat >/run/bin/stub <<'SH'
#!/bin/bash
set -eu
name=${0##*/}
echo "$name $*" >>/run/events
case "$name:$1" in
    systemctl:is-active) [[ $CASE != caddy-inactive ]] ;;
    systemctl:show)
        if [[ $3 == MainPID ]]; then
            if [[ $CASE == caddy-no-pid ]]; then echo 0; else echo 123; fi
        elif [[ $CASE == caddy-unit-race ]] && grep -q '^dependencies.sh' /run/events; then
            echo loaded
        else
            echo not-found
        fi ;;
    systemctl:enable) if [[ $2 == --now && $CASE == timers ]]; then exit 1; fi ;;
    systemctl:start) [[ $CASE != start ]] ;;
    systemctl:disable|systemctl:daemon-reload) ;;
    ss:-H)
        if [[ $2 == -ltnp ]]; then
            if [[ $CASE == caddy-ss-error ]]; then exit 1; fi
            if [[ $3 == *:443 ]]; then
                case $CASE in
                    caddy-other) echo 'users:(("other",pid=1234,fd=8))'; exit 0 ;;
                    caddy-shared) echo 'users:(("caddy",pid=123,fd=8),("other",pid=456,fd=9))'; exit 0 ;;
                    caddy-missing) exit 0 ;;
                esac
            fi
            echo 'users:(("caddy",pid=123,fd=8))'
        elif [[ $CASE == caddy-busy ]] || { [[ $CASE == caddy-race ]] && grep -q '^dependencies.sh' /run/events; }; then
            echo occupied
        elif [[ ($CASE == busy && $2 == -lun) || ($CASE == busy-tcp && $2 == -ltn) ]]; then
            echo occupied
        fi ;;
    nft:list) echo 'table inet host'
        if [[ $CASE == existing || $CASE == caddy-table ]]; then echo 'table inet tt_filter'; fi ;;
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
echo 'test "$CASE" != deploy' >>scripts/cert-deploy.sh
cat >scripts/install-endpoint.sh <<'SH'
set -eu
mkdir "$1"
test "$CASE" != download
printf '#!/bin/sh\nexit 99\n' >"$1/trusttunnel_endpoint"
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
if [[ $CASE == caddy* ]]; then
    if [[ $CASE == caddy-existing ]]; then mkdir /opt/trusttunnel; fi
    make install-caddy <<<'vpn.example
fixture
temporary-test-value' >/run/output 2>&1 || result=$?
    if grep -Ev '^(preflight.sh|dependencies.sh|endpoint-user.sh --pending-certificate|systemctl (show|is-active)|ss |nft list tables)' /run/events; then exit 1; fi
    if [[ $CASE == caddy ]]; then
        test "$result" = 0
        grep -q '^CADDY STAGED:' /run/output
        test -x /opt/trusttunnel/trusttunnel_endpoint
        grep -Fxq 'endpoint-user.sh --pending-certificate' /run/events
        python3 -c 'from lib.caddy_endpoint import validate; validate()'
        test ! -e /opt/trusttunnel/certs/key.pem
        test "$(stat -c %a /etc/tt-server/firewall.json)" = 600
        python3 -c 'import json; assert json.load(open("/etc/tt-server/firewall.json")) == dict(interface="eth0", addresses=["192.0.2.1"], port=8443)'

        if grep -Fq temporary-test-value /run/output; then exit 1; fi
        test "$(grep -c '^dependencies.sh' /run/events)" = 1
    else
        test "$result" != 0
        test ! -e /opt/trusttunnel/trusttunnel_endpoint
        if [[ $CASE == caddy-race ]]; then
            grep -q '^dependencies.sh' /run/events
            grep -q 'Required local TCP port occupied' /run/output
        elif [[ $CASE == caddy-unit-race ]]; then
            grep -q '^dependencies.sh' /run/events
            grep -q 'Existing endpoint unit' /run/output
        elif grep -q '^dependencies.sh' /run/events; then exit 1; fi
        if [[ $CASE == caddy-no-pid ]]; then grep -q 'Missing Caddy PID' /run/output; fi
    fi
    exit 0
fi
user=fixture
if [[ $CASE == invalid ]]; then user=invalid:name; fi
make install <<EOF >/run/output 2>&1 || result=$?
vpn.example
$user
temporary-test-value
EOF
if grep -Fq temporary-test-value /run/output /run/events; then exit 1; fi
test "$(grep -c '^certbot certonly' /run/events || true)" -le 1
if [[ $CASE == busy || $CASE == busy-tcp || $CASE == existing ]]; then
    if grep -q '^dependencies.sh' /run/events; then exit 1; fi
fi
timers='tt-firewall-watch.timer tt-update.timer tt-cert-reconcile.timer'
if compgen -G "/var/cache/tt-server/install-*" >/dev/null; then exit 1; fi
if [[ $CASE == success ]]; then
    test "$result" = 0
    grep -Fxq 'DOCTOR OK' /run/output
    grep -Fxq 'INSTALL OK' /run/output
    test "$(stat -c %a /etc/tt-server/firewall.json)" = 600
    for unit in systemd/*.{service,timer}; do cmp "$unit" "/etc/systemd/system/${unit##*/}"; done
    test -x /etc/letsencrypt/renewal-hooks/deploy/tt-cert-deploy.sh
    python3 -c 'from lib.caddy_endpoint import validate; validate(standalone=True)'
    grep -E '^(endpoint-user|firewall-ready|certbot|cert-deploy|systemctl (start|enable|disable|daemon-reload)|doctor)' /run/events |
        sed 's/ *$//' | diff -u - <(cat <<EXPECTED
endpoint-user.sh --pending-certificate
firewall-ready.sh --initial sample
certbot certonly --standalone --preferred-challenges http --keep-until-expiring -d vpn.example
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
    test "$(grep -c '^certbot certonly' /run/events)" = 1
else
    test "$result" != 0
    if grep -Fxq 'INSTALL OK' /run/output || grep -Fxq 'systemctl enable trusttunnel.service' /run/events; then exit 1; fi
    case "$CASE" in
        busy|busy-tcp) grep -Fq 'Required port occupied' /run/output ;;
        existing) grep -Fq 'Existing inet tt_filter' /run/output ;;
        invalid|download)
            test ! -f /etc/tt-server/firewall.json
            if grep -q '^certbot ' /run/events; then exit 1; fi ;;
        deploy) grep -q '^cert-deploy.sh' /run/events ;;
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
