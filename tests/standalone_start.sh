#!/bin/bash
# Called only on an ephemeral runner after the Caddy account test.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
sudo unshare --net --mount --propagation private bash -eu <<'NS'
set -o pipefail
umask 077
ip link set lo up
sysctl -qw net.ipv4.ip_unprivileged_port_start=0
mkdir -p /etc/letsencrypt
mount -t tmpfs tmpfs /etc/letsencrypt
mkdir -p /etc/letsencrypt/{live,archive}/vpn.test
archive=/etc/letsencrypt/archive/vpn.test
openssl req -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
    -days 30 -subj /CN=vpn.test -addext subjectAltName=DNS:vpn.test \
    -keyout "$archive/privkey1.pem" -out "$archive/fullchain1.pem"
for stem in fullchain privkey; do
    ln -s "$archive/${stem}1.pem" "/etc/letsencrypt/live/vpn.test/$stem.pem"
done
export SSL_CERT_FILE="$archive/fullchain1.pem"
# Keep the fixture separate from the Caddy profile created in the previous step.
work=$(mktemp -d /opt/standalone-XXXXXXXX)
python3 -B - "$work" <<'PY'
from pathlib import Path
import secrets, sys
from lib.caddy_endpoint import create
create(Path(sys.argv[1]), "vpn.test", "fixture", secrets.token_hex(24), standalone=True)
PY
cp /opt/trusttunnel/trusttunnel_endpoint "$work/"
mount --bind "$work" /opt/trusttunnel
sh scripts/endpoint-user.sh --pending-certificate
python3 -B - <<'PY'
from unittest.mock import patch
from lib import cert_deploy
with patch.object(cert_deploy, 'managed_port', return_value=443):
    cert_deploy.main()
PY
cd /opt/trusttunnel
unshare --pid --fork --mount-proc --kill-child bash -eu -o pipefail <<'START'
runuser -u trusttunnel -- ./trusttunnel_endpoint vpn.toml hosts.toml >/dev/null 2>&1 &
pid=$!
for _ in {1..80}; do
    kill -0 "$pid"
    if ss -Hlnut 'sport = :443' | grep -q '^udp' && ss -Hlnt 'sport = :443' | grep -q LISTEN; then
        openssl s_client -connect 127.0.0.1:443 -servername vpn.test -alpn h2 -verify_return_error \
            -verify_hostname vpn.test </dev/null | grep 'ALPN protocol: h2' >/dev/null
        echo 'PASS standalone initial certificate, TCP, UDP and trusted HTTP/2 handshake'
        exit 0
    fi
    sleep .1
done
exit 1
START
NS
