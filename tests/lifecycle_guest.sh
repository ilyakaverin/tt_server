#!/bin/bash
# This script only runs inside the networkless CI guest.
set -Eeuo pipefail
grep -qw tt_disposable=1 /proc/cmdline
[[ $(systemd-detect-virt) == qemu || $(systemd-detect-virt) == kvm ]]
trap 'echo "LAB FAIL: line $LINENO"; journalctl -b -u trusttunnel -u caddy -u tt-firewall-watch -n 16 -o cat; systemctl --no-block poweroff' ERR
export ACME_EMAIL=admin@example.test
cd /opt/tt-server
lab=/opt/lab
relay() {
    curl -fsS --noproxy '*' --retry 8 --retry-connrefused --retry-delay 1 --max-time 5 \
        --resolve relay.test:443:127.0.0.1 --cacert "$lab/relay.pem" https://relay.test/ | grep -Fx relay-ok
}
check_gateway() {
    relay
    python3 -m lib.endpoint_health
    python3 -m lib.firewall_watch | grep -Fx 'FIREWALL READY'
    python3 -c 'from lib.caddy_health import route; route()'
    systemctl is-active --quiet tt-firewall-watch.timer
}
sample() {
    echo "LAB START: idle sample $1"
    python3 - "$@" <<'PY'
import sys, time, subprocess
from pathlib import Path
def read():
    result = {}
    for unit in sys.argv[2:]:
        pid = subprocess.check_output(["systemctl", "show", "-p", "MainPID", "--value", unit], text=True).strip()
        pss = int(Path(f"/proc/{pid}/smaps_rollup").read_text().split("Pss:")[1].split()[0])
        usage = Path(f"/sys/fs/cgroup/system.slice/{unit}.service/cpu.stat").read_text()
        result[unit] = (pid, pss, int(usage.split("usage_usec ")[1].split()[0]))
    return result
time.sleep(2)
before = read()
start = time.monotonic()
time.sleep(10)
after = read()
elapsed = time.monotonic() - start
for unit, (pid, pss, usage) in after.items():
    assert pid == before[unit][0]
    print(f"LAB IDLE {sys.argv[1]} {unit} PSS_KiB={pss} CPU_percent={(usage-before[unit][2])/elapsed/10000:.3f}")
PY
}
issue() {
    local live=/etc/letsencrypt/live/vpn.test archive=/etc/letsencrypt/archive/vpn.test
    install -d -m 700 "$live" "$archive"
    openssl req -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
        -days 30 -subj /CN=vpn.test -addext subjectAltName=DNS:vpn.test \
        -keyout "$archive/privkey$1.pem" -out "$archive/fullchain$1.pem"
    for stem in fullchain privkey; do ln -sfn "$archive/$stem$1.pem" "$live/$stem.pem"; done
    SSL_CERT_FILE="$live/fullchain.pem" sh scripts/cert-deploy.sh
    install -d /usr/local/share/ca-certificates
    install -m 644 "$live/fullchain.pem" /usr/local/share/ca-certificates/vpn.crt
    update-ca-certificates >/dev/null
}
if [[ ! -f $lab/boot ]]; then
    echo 'LAB START: first boot'
    install -d "$lab/www" "$lab/saved"
    echo relay-ok > "$lab/www/index.html"
    openssl req -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
        -days 30 -subj /CN=relay.test -addext subjectAltName=DNS:relay.test \
        -keyout "$lab/relay.key" -out "$lab/relay.pem"
    cat > "$lab/Caddyfile" <<'EOF'
{
    admin off
    servers {
        protocols h1 h2
    }
}
https://relay.test {
    tls relay.pem relay.key
    reverse_proxy 127.0.0.1:8080
}
EOF
    cp "$lab/stock" "$lab/caddy"
    (cd "$lab" && cp -p caddy Caddyfile saved/ && sha256sum caddy Caddyfile > saved/SHA256SUMS)
    cat >/etc/systemd/system/caddy.service <<'EOF'
[Service]
WorkingDirectory=/opt/lab
Environment=ACME_EMAIL=admin@example.test
ExecStart=/opt/lab/caddy run --config Caddyfile
[Install]
WantedBy=multi-user.target
EOF
    cat >/etc/systemd/system/lab-relay.service <<'EOF'
[Service]
WorkingDirectory=/opt/lab/www
ExecStart=/usr/bin/python3 -m http.server 8080 --bind 127.0.0.1
[Install]
WantedBy=multi-user.target
EOF
    systemctl enable --now lab-relay.service caddy.service
    sleep 2
    relay
    sample stock caddy
    sh scripts/prepare-storage.sh
    install -d /opt/trusttunnel
    install -m 750 "$lab/endpoint" /opt/trusttunnel/trusttunnel_endpoint
    python3 - <<'PY'
from lib.caddy_endpoint import create, ROOT
from tests.snapshot_fixture import stage
from pathlib import Path
import secrets
create(ROOT, "vpn.test", "fixture", secrets.token_hex(18))
Path("/etc/tt-server/firewall.json").write_text('{"port":8443,"interface":"net0","addresses":["192.0.2.1"]}')
p = Path("/opt/lab/lists")
p.mkdir()
(p/"ipv4.txt").write_text("192.0.2.0/24\n")
(p/"ipv6.txt").write_text("2001:db8::/32\n")
Path("/opt/lab/id").write_text(stage(p, Path("/var/lib/tt-server/lists")).name)
PY
    sh scripts/endpoint-user.sh --pending-certificate
    cp systemd/{trusttunnel.service,tt-firewall-*} /etc/systemd/system/
    systemctl daemon-reload
    issue 1
    sh scripts/firewall-ready.sh --initial "$(cat "$lab/id")"
    systemctl enable --now trusttunnel.service tt-firewall-watch.timer
    systemctl stop caddy
    cp "$lab/l4" "$lab/caddy"
    cp templates/caddy-http01.caddy "$lab/"
    TPROXY_HOSTNAME=relay.test TT_VPN_HOSTNAME=vpn.test python3 -m lib.caddy_routes |
        sed '/^https:\/\/relay.test:8444 {/a\    tls relay.pem relay.key' > "$lab/Caddyfile"
    systemctl start caddy
    check_gateway
    sample shared caddy trusttunnel
    systemctl restart caddy
    check_gateway
    echo 'LAB PASS: Caddy restart'
    systemctl restart trusttunnel
    check_gateway
    echo 'LAB PASS: endpoint restart'
    issue 2
    cmp /etc/letsencrypt/live/vpn.test/fullchain.pem /opt/trusttunnel/certs/cert.pem
    check_gateway
    echo 'LAB PASS: active certificate replacement'
    cat /proc/sys/kernel/random/boot_id > "$lab/boot"
    sync
    systemctl --no-block reboot
else
    test "$(cat /proc/sys/kernel/random/boot_id)" != "$(cat "$lab/boot")"
    sleep 4
    check_gateway
    echo 'LAB PASS: new boot, routes and firewall'
    systemctl disable --now tt-firewall-watch.timer trusttunnel.service
    systemctl stop caddy
    cd "$lab"
    cp -p saved/caddy saved/Caddyfile .
    sha256sum -c saved/SHA256SUMS
    ./caddy validate --config Caddyfile
    systemctl start caddy
    relay
    nft delete table inet tt_filter
    test -z "$(ss -Hltn 'sport = :8443 or sport = :8444')"
    test "$(systemctl show -p ActiveState --value trusttunnel)" = inactive
    echo 'LAB PASS: reboot and rollback'
    systemctl --no-block poweroff
fi
