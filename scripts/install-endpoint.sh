#!/bin/bash
# Called after preflight. Only install into a new absolute directory.
set -euo pipefail
umask 077
dest=${1:?missing destination}
if [[ "$dest" != /* || -e "$dest" || -L "$dest" ]]; then
    echo "Expected a new absolute installation directory: $dest" >&2
    exit 1
fi
version=1.3.1
revision=113cdc89559b9d2698e1477b3d0af89e95c0b7cf
archive="trusttunnel-v$version-linux-x86_64.tar.gz"
manifest="$PWD/config/trusttunnel.sha256"
work=$(mktemp -d /tmp/tt-endpoint.XXXXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
fetch() {
    curl -q --proto '=https' --proto-redir '=https' -fsSL --retry 2 \
        --connect-timeout 15 --max-time 180 -o "$1" "$2"
}
fetch install.sh "https://raw.githubusercontent.com/TrustTunnel/TrustTunnel/$revision/scripts/install.sh"
fetch "$archive" "https://github.com/TrustTunnel/TrustTunnel/releases/download/v$version/$archive"
# Compare the entire manifest so a missing entry cannot skip a check.
sha256sum install.sh "$archive" > actual
if [[ $(<actual) != "$(<"$manifest")" ]]; then
    echo 'TrustTunnel SHA-256 mismatch. Installation aborted.' >&2
    exit 1
fi
# A default ACL on the destination parent can override umask. Keep the
# unpacked tree private until its mode is set, then publish without replacing.
stage=$(mktemp -d "$(dirname "$dest")/.tt-unpack.XXXXXXXXXX")
trap 'rm -rf -- "$work" "$stage"' EXIT
TAR_OPTIONS='--no-same-owner --no-same-permissions' USER=$(id -un) \
    sh ./install.sh -V "$version" -p "$work/$archive" -o "$stage/endpoint" >/dev/null
test -d "$stage/endpoint" && test ! -L "$stage/endpoint" || exit 1
chmod 0700 "$stage/endpoint"
mv -Tn -- "$stage/endpoint" "$dest"
if [[ -e "$stage/endpoint" ]]; then
    echo "Destination appeared during installation" >&2
    exit 1
fi
printf 'Verified endpoint unpacked into %s\n' "$dest"
