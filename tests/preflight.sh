#!/bin/bash
# Exercise the POSIX preflight with isolated OS metadata and command stubs.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
sed "s|/etc/os-release|$work/os-release|g" scripts/preflight.sh >"$work/check"
mkdir "$work/bin"
for cmd in apt-get dpkg dpkg-query systemctl flock; do
    ln -s /bin/true "$work/bin/$cmd"
done
for pair in 'id 0' 'uname x86_64' 'cat systemd'; do
    printf '#!/bin/sh\necho %s\n' "${pair#* }" >"$work/bin/${pair% *}"
    chmod +x "$work/bin/${pair% *}"
done

check_status() {
    local rc=0
    PATH="$work/bin" CLOUD_RC="$1" /bin/sh "$work/check" >"$work/out" 2>"$work/err" || rc=$?
    [[ "$rc" == "$2" ]]
    if [[ "$rc" == 0 ]]; then
        grep -q '^Preflight OK' "$work/out"
    else
        test ! -s "$work/out"
    fi
    if [[ -n "$3" ]]; then
        grep -Fq "$3" "$work/err"
    else
        test ! -s "$work/err"
    fi
}

for os in 'debian 13' 'ubuntu 24.04' 'ubuntu 26.04'; do
    printf 'ID=%s\nVERSION_ID=%s\n' "${os% *}" "${os#* }" >"$work/os-release"
    check_status absent 0 ''
    cat >"$work/bin/cloud-init" <<'STUB'
#!/bin/sh
[ "$*" = "status --wait" ] || exit 99
exit "$CLOUD_RC"
STUB
    chmod +x "$work/bin/cloud-init"
    check_status 0 0 ''
    check_status 2 0 'WARNING: cloud-init'
    check_status 1 1 'exit 1)'
    check_status 127 1 'exit 127)'
    rm "$work/bin/cloud-init"
    echo "$os preflight checks passed"
done

for os in 'ubuntu 22.04' 'ubuntu 24.10' 'debian 12' 'other 24.04'; do
    printf 'ID=%s\nVERSION_ID=%s\n' "${os% *}" "${os#* }" >"$work/os-release"
    check_status absent 1 'Unsupported distribution'
    echo "$os rejected as expected"
done
