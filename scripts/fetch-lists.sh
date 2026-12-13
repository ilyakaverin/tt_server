#!/bin/bash
# Build a candidate only; never modify active rules or last-good data.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ $# != 1 ]]; then echo "Usage: bash scripts/fetch-lists.sh NEW_OUTPUT_DIRECTORY" >&2; exit 2; fi
exec python3 -B -m lib.fetch_lists "$1"
