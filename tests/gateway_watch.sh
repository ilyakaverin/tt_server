#!/bin/bash
# Only a fresh GitHub-hosted VM. Never install these test units on a real host.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ $EUID != 0 && -n ${RUNNER_TEMP:-} ]]
work="$RUNNER_TEMP/gateway"
test -f "$work/checked"
for path in /opt/tt-server /opt/trusttunnel /etc/tt-server /var/lib/tt-server /etc/netns/tt-lab; do
    [[ ! -e $path && ! -L $path ]]
done
for unit in trusttunnel.service tt-firewall-{watch.service,watch.timer,stop.service}; do
    test "$(systemctl show -p LoadState --value "$unit")" = not-found
done
sudo ip netns add tt-lab
lab=(sudo ip netns exec tt-lab)
"${lab[@]}" ip link set lo up
"${lab[@]}" sysctl -qw net.ipv4.ip_unprivileged_port_start=0
sudo install -d /etc/netns/tt-lab
sudo install -m 644 "$work/hosts" /etc/netns/tt-lab/hosts
sudo install -d /opt/tt-server /opt/trusttunnel/certs
sudo cp -r lib scripts config tests /opt/tt-server/
sudo sh scripts/prepare-storage.sh
sudo install -m 750 "$work/endpoint" /opt/trusttunnel/trusttunnel_endpoint
sudo install -m 600 "$work"/{vpn,hosts,credentials}.toml /opt/trusttunnel/
sudo install -m 600 "$work"/certs/{cert,key}.pem /opt/trusttunnel/certs/
sudo sh scripts/endpoint-user.sh --pending-certificate
sudo chown root:trusttunnel /opt/trusttunnel/certs/{cert,key}.pem
sudo chmod 640 /opt/trusttunnel/certs/{cert,key}.pem
# The privileged ExecStartPre must also enter the test namespace, even if
# systemd skips the unit sandbox for commands prefixed with "+".
sudo tee /opt/tt-server/scripts/firewall-ready.sh >/dev/null <<'GATE'
#!/bin/sh
set -eu
cd /opt/tt-server
exec ip netns exec tt-lab /usr/bin/python3 -m lib.firewall_ready "$@"
GATE
for unit in trusttunnel.service tt-firewall-watch.service; do
    sed '/^\[Service\]/a NetworkNamespacePath=/run/netns/tt-lab' "systemd/$unit" |
        sudo tee "/etc/systemd/system/$unit" >/dev/null
done
sudo install -m 644 systemd/tt-firewall-{watch.timer,stop.service} /etc/systemd/system/
sudo systemctl daemon-reload
cleanup() {
    sudo systemctl stop tt-firewall-watch.timer trusttunnel.service || true
    sudo ip netns pids tt-lab | xargs -r sudo kill || true
}
trap cleanup EXIT
trap 'sudo journalctl -u tt-firewall-watch -u tt-firewall-stop -n 25 --no-pager' ERR
"${lab[@]}" python3 -B - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
from tests.snapshot_fixture import stage
Path("/etc/tt-server/firewall.json").write_text('{"port":8443,"interface":"net0","addresses":["192.0.2.1"]}')
with TemporaryDirectory() as d:
    p = Path(d)
    (p / "ipv4.txt").write_text("192.0.2.0/24\n")
    (p / "ipv6.txt").write_text("2001:db8::/32\n")
    snapshot = stage(p, Path("/var/lib/tt-server/lists"))
    subprocess.run(["python3", "-m", "lib.firewall_ready", "--initial", snapshot.name], check=True)
PY
sudo systemctl start trusttunnel.service
cd "$work"
mv checked previous-check
user=("${lab[@]}" setpriv --reuid="$(id -u)" --regid="$(id -g)" --clear-groups env
      HOME="$PWD" XDG_CONFIG_HOME="$PWD/config" XDG_DATA_HOME="$PWD/data" ACME_EMAIL=admin@example.test)
"${user[@]}" ./caddy run --config Caddyfile >watch-front.log 2>&1 &
front=$!
for _ in {1..100}; do
    if "${lab[@]}" ss -Hltn | grep -q ':443 '; then break; fi
    sleep .05
done
"${user[@]}" ./probe 127.0.0.1:443 <password
"${user[@]}" TT_GATEWAY_TEST=1 ./relay-test -test.v -test.run '^TestRenewalContinuity$' >watch-relay.log 2>&1 &
monitor=$!
for _ in {1..100}; do
    if grep -q 'RELAY READY' watch-relay.log; then break; fi
    sleep .05
done
grep -q 'RELAY READY' watch-relay.log
sudo systemctl start tt-firewall-watch.timer
for _ in {1..100}; do
    if sudo journalctl -u tt-firewall-watch -o cat | grep -Fxq 'FIREWALL READY'; then break; fi
    sleep .1
done
sudo systemctl is-active --quiet trusttunnel.service
sudo journalctl -u tt-firewall-watch -o cat | grep -Fx 'FIREWALL READY'
"${lab[@]}" nft list table inet tt_filter >/dev/null
started=$SECONDS
"${lab[@]}" nft delete table inet tt_filter
for _ in {1..90}; do
    if [[ $(systemctl show -p ActiveState --value trusttunnel.service) == inactive ]]; then break; fi
    sleep .5
done
test "$(systemctl show -p ActiveState --value trusttunnel.service)" = inactive
systemctl is-failed --quiet tt-firewall-watch.service
sudo journalctl -u tt-firewall-watch -o cat | grep -F 'FIREWALL CHECK FAILED'
test "$(systemctl show -p Result --value tt-firewall-stop.service)" = success
test -z "$("${lab[@]}" ss -Hltn 'sport = :8443')"
echo "PASS: systemd stopped endpoint after filter loss in $((SECONDS-started))s"
kill -0 "$front" "$monitor"
touch checked
wait "$monitor"
grep 'PASS: shared gateway' watch-relay.log
