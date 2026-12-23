#!/bin/sh
set -eu
fail() { printf '%s\n' "$*" >&2; exit 1; }
[ "$(id -u)" = 0 ] || fail "Run as root"
[ "$(uname -m)" = x86_64 ] || fail "Unsupported architecture"
[ -r /etc/os-release ] || fail "Missing OS metadata"
. /etc/os-release
case "${ID:-}:${VERSION_ID:-}" in
  ubuntu:24.04|ubuntu:26.04|debian:13) ;;
  *) fail "Unsupported distribution" ;;
esac
[ "$(cat /proc/1/comm)" = systemd ] || fail "systemd required"
for cmd in apt-get dpkg dpkg-query systemctl flock; do
  command -v "$cmd" >/dev/null || fail "Missing $cmd"
done
audit=$(dpkg --audit)
[ -z "$audit" ] || fail "Unfinished package operations: $audit"
if command -v cloud-init >/dev/null; then
  rc=0
  cloud-init status --wait >/dev/null || rc=$?
  case "$rc" in
    0) ;;
    2) echo "WARNING: cloud-init completed with recoverable errors. Check cloud-init status --long." >&2 ;;
    *) fail "cloud-init status --wait failed (exit $rc)" ;;
  esac
fi
printf 'Preflight OK: %s %s\n' "$ID" "$VERSION_ID"
