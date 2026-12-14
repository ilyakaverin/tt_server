#!/bin/sh
set -eu
[ "$(id -u)" -eq 0 ] || exit 1
matches_type() {
    case "$2" in
        dir) [ -d "$1" ] ;;
        file) [ -f "$1" ] ;;
        *) return 1 ;;
    esac
}
check_path() {
    mode=$(stat -c %a "$1")
    if [ -L "$1" ] || ! matches_type "$1" "$2" ||
       [ "$(stat -c %u "$1")" != 0 ] ||
       [ "$((0$mode & 06022))" -ne 0 ]; then
        echo "Unsafe endpoint path (type, owner or permissions): $1" >&2
        exit 1
    fi
}
check_path /opt/trusttunnel dir
cd /opt/trusttunnel
check_path trusttunnel_endpoint file
for f in vpn.toml hosts.toml credentials.toml rules.toml certs/cert.pem certs/key.pem; do
    [ -f "$f" ] && [ ! -L "$f" ] || exit 1
done
[ -d certs ] && [ ! -L certs ] || exit 1
if systemctl is-active --quiet trusttunnel; then
    echo 'Stop TrustTunnel first' >&2
    exit 1
fi
getent group trusttunnel >/dev/null || groupadd --system trusttunnel
if ! getent passwd trusttunnel >/dev/null; then
    useradd --system --gid trusttunnel --home-dir /opt/trusttunnel --no-create-home --shell /usr/sbin/nologin trusttunnel
fi
[ "$(id -u trusttunnel)" -ne 0 ]
[ "$(id -gn trusttunnel)" = trusttunnel ]
[ "$(getent passwd trusttunnel | cut -d: -f7)" = /usr/sbin/nologin ]
chown root:trusttunnel vpn.toml hosts.toml credentials.toml rules.toml certs certs/cert.pem certs/key.pem
chmod 640 vpn.toml hosts.toml credentials.toml rules.toml certs/cert.pem certs/key.pem
chmod 750 certs
chown root:trusttunnel . trusttunnel_endpoint
chmod 0750 . trusttunnel_endpoint
# Expand $f in the service user's shell.
# shellcheck disable=SC2016
runuser -u trusttunnel -- sh -ec '
    for f in vpn.toml hosts.toml credentials.toml rules.toml certs/cert.pem certs/key.pem; do
        test -r "$f"
        test ! -w "$f"
        echo "$f: PASS"
    done
    ./trusttunnel_endpoint --version
'
