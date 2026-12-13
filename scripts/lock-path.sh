#!/bin/sh
# Shared by the POSIX bootstrap and Python jobs. /run is root-owned.
set -eu
case "${1:-}" in
    cert|update|install|deps|website) ;;
    *) echo "Invalid lock name" >&2; exit 1 ;;
esac
test "$(id -u)" = 0
umask 077
dir=/run/tt-server
mkdir -m 0700 "$dir" 2>/dev/null || test -d "$dir"
if [ -L "$dir" ] || [ "$(stat -c '%u:%a' "$dir")" != 0:700 ]; then
    echo "Unsafe runtime directory" >&2
    exit 1
fi
path="$dir/$1.lock"
if [ -e "$path" ] || [ -L "$path" ]; then
    if [ -L "$path" ] || [ ! -f "$path" ] || [ "$(stat -c '%u:%a:%h' "$path")" != 0:600:1 ]; then
        echo "Unsafe runtime lock" >&2
        exit 1
    fi
fi
: >>"$path"
printf '%s\n' "$path"
