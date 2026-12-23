#!/bin/bash
# Run with unshare -Ur bash tests/endpoint_user.sh as an ordinary user.
set -euo pipefail
[[ $(id -u) == 0 ]] || exit 1
umask 077
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work"/trusttunnel/certs
cd "$work"/trusttunnel
touch vpn.toml hosts.toml credentials.toml rules.toml certs/{cert,key}.pem
touch trusttunnel_endpoint
chmod 700 trusttunnel_endpoint
# Only UID/GID 0 are mapped. Stub account management and the final user probe.
{
    cat <<'STUB'
systemctl() { return 1; }
getent() { echo 'trusttunnel:x:100:100::/:/usr/sbin/nologin'; }
id() { case "$*" in '-u trusttunnel') echo 100;; '-gn trusttunnel') echo trusttunnel;; *) command id "$@";; esac; }
chown() { test "$1" = root:trusttunnel; }
runuser() { :; }
STUB
    sed "s@/opt/trusttunnel@$work/trusttunnel@g" "$OLDPWD/scripts/endpoint-user.sh"
} > "$work"/setup
sh "$work"/setup
mv certs/key.pem "$work"/key
if sh "$work"/setup; then exit 1; fi
sh "$work"/setup --pending-certificate
mv "$work"/key certs/key.pem
[[ $(stat -c %a .) == 750 && $(stat -c %a trusttunnel_endpoint) == 750 ]]
[[ $(stat -c %a certs) == 750 && $(stat -c %a credentials.toml) == 640 ]]
for path in . trusttunnel_endpoint; do
    chmod g+w "$path"
    if sh "$work"/setup 2>"$work"/error; then exit 1; fi
    grep -q 'Unsafe endpoint path' "$work"/error
    chmod 750 "$path"
done
rm trusttunnel_endpoint
mkdir trusttunnel_endpoint
if sh "$work"/setup 2>"$work"/error; then exit 1; fi
grep -q 'Unsafe endpoint path' "$work"/error
rmdir trusttunnel_endpoint
ln -s /bin/true trusttunnel_endpoint
if sh "$work"/setup 2>"$work"/error; then exit 1; fi
grep -q 'Unsafe endpoint path' "$work"/error
cd "$work"
mv trusttunnel original
touch trusttunnel
if sh "$work"/setup 2>"$work"/error; then exit 1; fi
grep -q 'Unsafe endpoint path' "$work"/error
echo 'Endpoint permission checks passed'
