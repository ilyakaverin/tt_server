#!/bin/bash
# GitHub runner only. Network, mounts and child processes are disposable.
set -euo pipefail
umask 077
root=$PWD
cd "$1"
cp "$root/templates/caddy-http01.caddy" .
cp "$root/tests/gateway.py" .
openssl req -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
    -days 1 -subj /CN=proxy.example.com -addext subjectAltName=DNS:proxy.example.com \
    -keyout relay.key -out relay-root.pem
PYTHONPATH="$root" python3 -B gateway.py prepare
echo '127.0.0.1 localhost proxy.example.com' > hosts
touch client.log
sudo unshare --net --mount --pid --fork --mount-proc --kill-child --propagation private \
    bash -seu -- "$(id -u)" "$(id -g)" <<'NS'
set -o pipefail
mount --bind "$PWD/hosts" /etc/hosts
ip link set lo up
sysctl -qw net.ipv4.ip_unprivileged_port_start=0
export HOME="$PWD" XDG_CONFIG_HOME="$PWD/config" XDG_DATA_HOME="$PWD/data"
export ACME_EMAIL=admin@example.test
user=(setpriv --reuid="$1" --regid="$2" --clear-groups)
for side in client origin; do
    if [[ $side == client ]]; then subnet=192.0.2; else subnet=198.51.100; fi
    unshare --net sleep 100 &
    peer=$!
    for i in {1..100}; do
        if [[ $(readlink "/proc/$peer/ns/net") != "$(readlink /proc/self/ns/net)" ]]; then break; fi
        sleep .02
    done
    ip link add "$side" type veth peer name eth0 netns "$peer"
    ip addr add "$subnet.1/24" dev "$side"
    ip link set "$side" up
    remote=(nsenter -t "$peer" -n)
    "${remote[@]}" ip link set lo up
    "${remote[@]}" ip addr add "$subnet.2/24" dev eth0
    "${remote[@]}" ip link set eth0 up
    "${remote[@]}" sysctl -qw net.ipv4.ip_unprivileged_port_start=0
    if [[ $side == client ]]; then
        client=("${remote[@]}" "${user[@]}")
    else
        # Endpoint rejects documentation destinations. Route this alias only inside the lab.
        "${remote[@]}" ip addr add 192.0.0.9/32 dev lo
        ip route add 192.0.0.9/32 via 198.51.100.2 dev origin
        origin=("${remote[@]}" "${user[@]}")
    fi
done
"${origin[@]}" python3 -u gateway.py origin &
observer=$!
"${user[@]}" ./endpoint vpn.toml hosts.toml >endpoint.log 2>&1 &
"${user[@]}" ./caddy run --config Caddyfile >front.log 2>&1 &
for i in {1..100}; do
    if [[ -f origin-ready ]] && ss -Hltn | grep -q ':443 ' && ss -Hltn | grep -q ':8443 '; then break; fi
    sleep .05
done
"${user[@]}" ./probe 127.0.0.1:443 <password
"${user[@]}" env TT_GATEWAY_TEST=1 ./relay-test -test.v -test.run '^TestRenewalContinuity$' >relay.log 2>&1 &
monitor=$!
for i in {1..100}; do
    if grep -q 'RELAY READY' relay.log; then break; fi
    sleep .05
done
grep -q 'RELAY READY' relay.log || { grep -E 'FAIL|relay_renewal_test.go:' relay.log; exit 1; }
"${client[@]}" ./client -c client.toml >client.log 2>&1 &
"${client[@]}" python3 -u gateway.py client
wait "$observer"
touch checked
wait "$monitor"
grep 'PASS: shared' relay.log
NS
