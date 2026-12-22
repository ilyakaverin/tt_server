#!/bin/bash
# CI-only disposable Ubuntu runner. No public ACME directory or real hostnames.
set -euo pipefail
[[ $# == 2 && $1 == /* && $2 == /* ]]
unshare --net --mount --pid --fork --kill-child --propagation private bash -seu -- "$1" "$2" <<'NS'
set -o pipefail
ip link set lo up
mount -t tmpfs tmpfs /srv
mount -t tmpfs tmpfs /etc/letsencrypt
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
chmod 755 "$work"
printf '127.0.0.1 localhost vpn.test relay.test\n' > "$work/hosts"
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
    servers {
        protocols h1 h2
    }
}
relay.test {
    tls internal
    respond "relay-ok"
}
import http01.caddy vpn.test
EOF
python3 -B -c 'from lib.acme_webroot import prepare; prepare()'
printf hidden > /srv/tt-acme/private.txt
HOME="$work/state" XDG_DATA_HOME="$work/state" XDG_CONFIG_HOME="$work/state" \
    setpriv --reuid=nobody --regid=nogroup --clear-groups --inh-caps=+net_bind_service \
    --ambient-caps=+net_bind_service ./caddy run --config Caddyfile >caddy.log 2>&1 &
server=$!
root="$work/state/caddy/pki/authorities/local/root.crt"
relay() { curl --noproxy '*' -fsS --max-time 3 --cacert "$root" https://relay.test/; }
fingerprint() { openssl s_client -connect 127.0.0.1:443 -servername relay.test </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256; }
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
NS
