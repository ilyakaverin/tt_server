#!/bin/sh
set -eu
[ "$(id -u)" -eq 0 ] || exit 1
umask 077
for dir in /etc/tt-server /var/lib/tt-server /var/cache/tt-server /var/backups/tt-server /var/lib/tt-server/lists; do
    if [ -L "$dir" ]; then
        echo "Refusing symbolic link: $dir" >&2
        exit 1
    fi
    install -d -o root -g root -m 0700 "$dir"
done
