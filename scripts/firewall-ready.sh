#!/bin/sh
set -eu
cd /opt/tt-server
exec /usr/bin/python3 -m lib.firewall_ready "$@"
