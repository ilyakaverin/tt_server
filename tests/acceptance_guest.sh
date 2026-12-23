#!/bin/bash
# Destructive firewall checks exclusively inside the offline CI guest.
set -Eeuo pipefail
grep -qw tt_disposable=1 /proc/cmdline
[[ $(systemd-detect-virt) == qemu || $(systemd-detect-virt) == kvm ]]
[[ $(ls /sys/class/net) == lo ]]
trap 'echo "LAB FAIL: line $LINENO"; journalctl -b -u trusttunnel -u nftables -u tt-firewall-watch -n 20 -o cat; systemctl --no-block poweroff' ERR
cd /opt/tt-server
ip link add net0 type dummy
ip addr add 192.0.2.1/24 dev net0
ip link set net0 up
ip route add default dev net0
echo 'flush ruleset' > /etc/nftables.conf
systemctl start nftables.service
sh scripts/prepare-storage.sh
install -d /opt/trusttunnel
install -m 750 /opt/lab/endpoint /opt/trusttunnel/trusttunnel_endpoint
python3 -B - <<'PY'
import secrets
from pathlib import Path
from lib.caddy_endpoint import create, ROOT
from tests.snapshot_fixture import stage
create(ROOT, "vpn.test", "fixture", secrets.token_hex(24), standalone=True)
Path("/etc/tt-server/firewall.json").write_text('{"port":443,"interface":"net0","addresses":["192.0.2.1"]}')
p = Path("/opt/lab/lists")
p.mkdir()
(p/"ipv4.txt").write_text("198.51.100.0/24\n")
(p/"ipv6.txt").write_text("2001:db8::/32\n")
Path("/opt/lab/id").write_text(stage(p, Path("/var/lib/tt-server/lists")).name)
PY
sh scripts/endpoint-user.sh --pending-certificate
cp systemd/*.{service,timer} /etc/systemd/system/
systemctl daemon-reload
archive=/etc/letsencrypt/archive/vpn.test
live=/etc/letsencrypt/live/vpn.test
install -d -m 700 "$archive" "$live"
openssl req -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
    -days 30 -subj /CN=vpn.test -addext subjectAltName=DNS:vpn.test \
    -keyout "$archive/privkey1.pem" -out "$archive/fullchain1.pem"
for stem in fullchain privkey; do ln -s "$archive/${stem}1.pem" "$live/$stem.pem"; done
SSL_CERT_FILE="$live/fullchain.pem" sh scripts/cert-deploy.sh
sh scripts/firewall-ready.sh --initial "$(cat /opt/lab/id)"
systemctl enable --now trusttunnel.service tt-firewall-watch.timer tt-update.timer tt-cert-reconcile.timer certbot.timer
sleep 3
python3 -Bu - <<'PY'
import ssl, socket, subprocess, time
from tests import runtime_hardening as runtime, nftables_restart as nft
ctx = ssl.create_default_context(cafile="/etc/letsencrypt/live/vpn.test/fullchain.pem")
ctx.set_alpn_protocols(["h2"])
with socket.create_connection(("127.0.0.1", 443), timeout=5) as conn:
    with ctx.wrap_socket(conn, server_hostname="vpn.test") as tls:
        assert tls.selected_alpn_protocol() == "h2"
        runtime.observe(3)
print("LAB PASS: installed sandbox and descriptor limits during TLS")
before = nft.healthy_sample()
since = time.monotonic_ns() // 1000
subprocess.run(["systemctl", "restart", "nftables.service"], check=True)
time.sleep(2)
after = nft.healthy_sample()
print("Restart evidence", before, after)
nft.verify(before, after, since)
print("LAB PASS: nftables restart ordering and new table")
PY
systemctl stop nftables
test "$(systemctl is-active trusttunnel || true)" = inactive
systemctl start nftables
test "$(systemctl is-active trusttunnel || true)" = inactive
make start
sleep 2
make doctor
echo 'LAB PASS: stop propagation and explicit recovery'
# Keep below the real service start limit. Each cycle includes a timer firing.
for iteration in 1 2 3; do
    sleep 22
    systemctl restart tt-firewall-watch.timer
    sleep 1
    systemctl restart trusttunnel
    sleep 3
    systemctl is-active trusttunnel tt-firewall-watch.timer
    python3 -m lib.firewall_watch
    echo "LAB PASS: restart $iteration"
done
test "$(systemctl show -p ExecMainStartTimestampMonotonic --value tt-firewall-stop.service)" = 0
journalctl -b -u tt-firewall-watch.service -o cat | grep 'FIREWALL'
nft delete table inet tt_filter
for _ in {1..55}; do
    if [[ $(systemctl show -p ActiveState --value trusttunnel) == inactive ]]; then break; fi
    sleep 1
done
test "$(systemctl show -p ActiveState --value trusttunnel)" = inactive
test "$(systemctl show -p ExecMainStartTimestampMonotonic --value tt-firewall-stop.service)" -gt 0
systemctl reset-failed tt-firewall-watch.service
make start
sleep 3
make doctor
echo 'LAB PASS: firewall and watchdog acceptance'
systemctl --no-block poweroff
