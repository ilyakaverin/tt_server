#!/bin/bash
# CI-only disposable Ubuntu runner. No public ACME directory or real hostnames.
set -euo pipefail
[[ $# == 3 && $1 == /* && $2 == /* && $3 == /* ]]
unshare --net --mount --pid --fork --kill-child --propagation private bash -seu -- "$1" "$2" "$3" <<'NS'
set -o pipefail
ip link set lo up
for path in /srv /opt /etc/tt-server /var/backups /run; do
    mount -t tmpfs tmpfs "$path"
done
mkdir /opt/tt-server
cp -r lib scripts config /opt/tt-server/
install -d -m 700 /var/backups/tt-server
printf '{"port":8443}\n' > /etc/tt-server/firewall.json
mount -t tmpfs tmpfs /etc/letsencrypt
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
chmod 755 "$work"
printf '127.0.0.1 localhost vpn.test proxy.example.com\n' > "$work/hosts"
mount --bind "$work/hosts" /etc/hosts
install -m 755 "$1" "$work/caddy"
install -m 644 templates/caddy-http01.caddy "$work/http01.caddy"
install -d -o nobody -g nogroup -m 700 "$work/state"
export PYTHONPATH="$PWD"
cd "$work"
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1 \
    -subj /CN=localhost -addext 'subjectAltName=IP:127.0.0.1,DNS:localhost' \
    -keyout ca.key -out ca.pem
cat > pebble.json <<'EOF'
{"pebble":{"listenAddress":"127.0.0.1:14000","managementListenAddress":"127.0.0.1:15000",
"certificate":"ca.pem","privateKey":"ca.key","httpPort":80,"tlsPort":443,
"profiles":{"default":{"description":"test","validityPeriod":7776000}}}}
EOF
PEBBLE_VA_NOSLEEP=1 PEBBLE_WFE_NONCEREJECT=0 "$2" -config pebble.json >pebble.log 2>&1 &
ca=$!
cat > Caddyfile <<'EOF'
{
    admin off
    skip_install_trust
    renew_interval 2s
    servers {
        protocols h1 h2
    }
}
proxy.example.com {
    tls {
        issuer internal {
            lifetime 90s
        }
    }
    handle /api/* {
        reverse_proxy 127.0.0.1:18080
    }
    handle {
        respond "relay-ok"
    }
}
import http01.caddy vpn.test
EOF
install -m 755 "$3" ./relay-test
python3 -B -c 'from lib.acme_webroot import prepare; prepare()'
printf hidden > /srv/tt-acme/private.txt
HOME="$work/state" XDG_DATA_HOME="$work/state" XDG_CONFIG_HOME="$work/state" \
    setpriv --reuid=nobody --regid=nogroup --clear-groups --inh-caps=+net_bind_service \
    --ambient-caps=+net_bind_service ./caddy run --config Caddyfile >caddy.log 2>&1 &
server=$!
root="$work/state/caddy/pki/authorities/local/root.crt"
relay() { curl --noproxy '*' -fsS --max-time 3 --cacert "$root" https://proxy.example.com/; }
fingerprint() { openssl s_client -connect 127.0.0.1:443 -servername proxy.example.com </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256; }
for i in {1..100}; do
    if ! kill -0 "$ca" "$server"; then cat caddy.log pebble.log; exit 1; fi
    if [[ -s $root ]] && [[ $(relay 2>/dev/null) == relay-ok ]] && curl -fsS --cacert ca.pem https://127.0.0.1:14000/dir >/dev/null 2>&1; then break; fi
    sleep .1
done
test "$(relay)" = relay-ok
before=$(fingerprint)
python3 -B - <<'PY'
from lib.acme_webroot import prepare, probe
probe("vpn.test", prepare())
PY
for path in / /private.txt /.well-known/acme-challenge/unknown; do
    test "$(curl -sS -o /dev/null -w '%{http_code}' "http://vpn.test$path")" = 404
done
curl -fsS --cacert ca.pem https://127.0.0.1:15000/roots/0 > test-root.pem
REQUESTS_CA_BUNDLE="$work/ca.pem" SSL_CERT_FILE="$work/test-root.pem" python3 -B - <<'PY'
import subprocess
from lib.acme_webroot import certbot_args
from tests.acme_pair import exercise
def issue(*extra):
    subprocess.run(certbot_args("vpn.test") + [
        "--server", "https://127.0.0.1:14000/dir", "--non-interactive", "--agree-tos",
        "--register-unsafely-without-email", "--work-dir", "work", "--logs-dir", "logs",
        *extra], check=True, timeout=90)
issue()
exercise(lambda: issue("--force-renewal"))
PY
openssl x509 -in /etc/letsencrypt/live/vpn.test/cert.pem -noout -checkhost vpn.test | grep -F 'does match'
grep -Eq '^authenticator *= *webroot$' /etc/letsencrypt/renewal/vpn.test.conf
test -z "$(find /srv/tt-acme/.well-known/acme-challenge -type f -print -quit)"
kill -0 "$server"
test "$(relay)" = relay-ok
test "$(fingerprint)" = "$before"
echo "PASS: Certbot HTTP-01 on TCP 80, challenge cleanup, same relay certificate and Caddy PID"

# Check actual Certbot renewal and the deployed hook on a stopped endpoint.
# Only systemd state is stubbed. Fail any attempt to modify a service.
mv endpoint /opt/trusttunnel
mv backups /var/backups/tt-server/previous
cat > /opt/trusttunnel/hosts.toml <<'EOF'
[[main_hosts]]
hostname = "vpn.test"
cert_chain_path = "certs/cert.pem"
private_key_path = "certs/key.pem"
EOF
mkdir -p /etc/letsencrypt/renewal-hooks/deploy "$work/bin"
install -m 755 /opt/tt-server/scripts/cert-deploy.sh /etc/letsencrypt/renewal-hooks/deploy/tt-cert-deploy.sh
cat > "$work/bin/systemctl" <<'EOF'
#!/bin/sh
test "$*" = "show -p ActiveState --value trusttunnel.service" || exit 99
echo inactive
EOF
chmod 755 "$work/bin/systemctl"
install -m 644 "$root" relay-root.pem
setpriv --reuid=nobody --regid=nogroup --clear-groups ./relay-test \
    -test.v -test.run '^TestRenewalContinuity$' -test.timeout 210s >relay.log 2>&1 &
monitor=$!
for i in {1..100}; do
    if grep -q 'RELAY READY' relay.log; then break; fi
    if ! kill -0 "$monitor"; then cat relay.log; exit 1; fi
    sleep .1
done
grep -q 'RELAY READY' relay.log
cp /opt/trusttunnel/certs/cert.pem prior.pem
PATH="$work/bin:$PATH" REQUESTS_CA_BUNDLE="$work/ca.pem" SSL_CERT_FILE="$work/test-root.pem" \
    timeout 90 certbot renew --cert-name vpn.test --non-interactive --force-renewal \
    --no-random-sleep-on-renew --server https://127.0.0.1:14000/dir --work-dir work --logs-dir logs
cmp /etc/letsencrypt/live/vpn.test/fullchain.pem /opt/trusttunnel/certs/cert.pem
cmp /etc/letsencrypt/live/vpn.test/privkey.pem /opt/trusttunnel/certs/key.pem
if cmp -s prior.pem /opt/trusttunnel/certs/cert.pem; then exit 1; fi
touch vpn-renewed
if ! wait "$monitor"; then cat relay.log; tail -15 caddy.log; exit 1; fi
grep 'PASS: relay certificate rotated' relay.log
kill -0 "$server"
test "$(relay)" = relay-ok
echo "PASS: Certbot renew deployed the changed VPN pair without restarting Caddy"
NS
