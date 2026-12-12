#!/bin/sh
set -eu
cd "$(dirname "$0")"
sh scripts/preflight.sh
sh scripts/dependencies.sh
make check
printf '%s\n' "Bootstrap complete. Run make install on a fresh server only."
