#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
sh scripts/preflight.sh
exec 9>/run/lock/tt-server-deps.lock
flock -w 120 9
set --
for pkg in make bash python3 git curl ca-certificates gnupg nftables iproute2 certbot gzip tar; do
  status=$(dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null || :)
  [ "$status" = "install ok installed" ] || set -- "$@" "$pkg"
done
if [ "$#" -gt 0 ]; then
  apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
  DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=120 -o Acquire::Retries=3 install -y --no-install-recommends "$@"
fi
printf '%s\n' "Dependencies ready"
