#!/bin/bash
# Offline installer tests with a stub downloader and harmless local payloads.
set -euo pipefail
cd "$(dirname "$0")/.."
installer="$PWD/scripts/install-endpoint.sh"
export fixture
fixture=$(mktemp -d)
trap 'rm -rf -- "$fixture"' EXIT
cd "$fixture"
mkdir config
archive=trusttunnel-v1.3.1-linux-x86_64.tar.gz
printf 'test archive' > "$archive"
cat >install.sh <<'STUB'
set -eu
test "$1" = -V && test "$2" = 1.3.1 || exit 1
test "$3" = -p && test -f "$4" || exit 1
test "$5" = -o || exit 1
mkdir -m 0777 "$6"
STUB
sha256sum install.sh "$archive" >config/trusttunnel.sha256
cat >curl <<'STUB'
#!/bin/bash
set -eu
while [[ "$1" != -o ]]; do shift; done
case "$3" in
    https://raw.githubusercontent.com/TrustTunnel/TrustTunnel/*/scripts/install.sh)
        [[ "$3" =~ /[a-f0-9]{40}/scripts/install.sh$ ]] || exit 1 ;;
    https://github.com/TrustTunnel/TrustTunnel/releases/download/v1.3.1/trusttunnel-v1.3.1-linux-x86_64.tar.gz) ;;
    *) exit 1 ;;
esac
cp "$fixture/$2" "$2"
if [[ "$2" = "$damage" ]]; then echo '# corrupt' >>"$2"; fi
STUB
chmod +x curl
export PATH="$fixture:$PATH"
for damage in install.sh "$archive"; do
    if damage="$damage" bash "$installer" "$fixture/out" 2>error; then exit 1; fi
    grep -q 'SHA-256 mismatch' error
    test ! -e out
done
damage='' bash "$installer" "$fixture/out"
test -d out
test "$(stat -c %a out)" = 700
if damage='' bash "$installer" "$fixture/out" 2>error; then exit 1; fi
grep -q 'Expected a new' error
sed -i '2d' config/trusttunnel.sha256
if damage='' bash "$installer" "$fixture/missing" 2>error; then exit 1; fi
grep -q 'SHA-256 mismatch' error
echo 'Pinned installer checks passed'
