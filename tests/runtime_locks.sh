#!/bin/bash
# Run as an ordinary user with unshare -Ur bash tests/runtime_locks.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(id -u) == 0 ]]
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/scripts" "$work/lib"
cp lib/{__init__,runtime_lock}.py "$work/lib"
sed "s|^dir=/run/tt-server$|dir=$work/runtime|" scripts/lock-path.sh >"$work/scripts/lock-path.sh"
cd "$work"
for name in cert update install deps website; do
    path=$(sh scripts/lock-path.sh "$name")
    [[ $(stat -c '%u:%a' "$path") == 0:600 ]]
done
[[ $(stat -c '%u:%a' runtime) == 0:700 ]]
exec 9>>runtime/cert.lock
flock -x 9
python3 -B - <<'PY'
import fcntl
from lib.runtime_lock import runtime_lock
with runtime_lock("cert") as stream:
    try:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        pass
    else:
        raise AssertionError("certificate lock not shared")
PY
reject() {
    if sh scripts/lock-path.sh "$1" >/dev/null 2>&1; then exit 1; fi
}
reject ../unexpected
chmod 755 runtime
reject deps
chmod 700 runtime
mv runtime/deps.lock target
ln -s ../target runtime/deps.lock
reject deps
ln runtime/update.lock second
reject update
mv runtime actual
ln -s actual runtime
reject website
echo 'Runtime lock checks passed'
