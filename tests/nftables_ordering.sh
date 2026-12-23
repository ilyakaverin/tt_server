#!/bin/bash
# Static dependency test only. No running manager, firewall or endpoint needed.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cp systemd/tt-*.service systemd/tt-*.timer "$work/"
# Replace only the absent endpoint executable for systemd-analyze verify.
sed 's|^ExecStart=/opt/trusttunnel/trusttunnel_endpoint .*|ExecStart=/bin/true|' \
    systemd/trusttunnel.service >"$work/trusttunnel.service"
cat >"$work/nftables.service" <<'UNIT'
[Unit]
DefaultDependencies=no
Before=network-pre.target
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/true
ExecStop=/bin/true
UNIT
if ! SYSTEMD_LOG_LEVEL=debug LC_ALL=C systemd-analyze verify \
    "$work"/*.service "$work"/*.timer >"$work/log" 2>&1; then
    tail -40 "$work/log" >&2
    exit 1
fi
grep -F 'After: nftables.service' "$work/log"
grep -F 'PartOf: nftables.service' "$work/log"
grep -Fx 'ExecStartPre=+/bin/sh /opt/tt-server/scripts/firewall-ready.sh' "$work/trusttunnel.service"
