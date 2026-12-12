#!/bin/bash
set -euo pipefail
cd /opt/tt-server
test "$(id -u)" = 0
systemctl is-active --quiet trusttunnel.service
exec 9>/run/lock/tt-server-website.lock
flock -x 9
vpn=/opt/trusttunnel/vpn.toml
site=/var/www/tt-website
repo=/opt/space-creating
# Refuse incompatible existing reverse proxy settings before changing services.
python3 - "$vpn" <<'PY'
import sys,tomllib
with open(sys.argv[1],"rb") as f:
    config=tomllib.load(f)
expected={"server_address":"127.0.0.1:8080","path_mask":"/","h3_backward_compatibility":False}
if "reverse_proxy" in config and config["reverse_proxy"] != expected:
    raise SystemExit("Existing incompatible reverse proxy configuration")
PY
if ! command -v nginx >/dev/null; then
    systemctl mask nginx.service
    apt-get update
    apt-get install -y --no-install-recommends nginx
fi
if [ ! -e "$repo" ]; then
    git clone --depth 1 --branch master https://github.com/ilyakaverin/space-creating.git "$repo"
fi
test "$(git -C "$repo" remote get-url origin)" = https://github.com/ilyakaverin/space-creating.git
test -f "$repo/public/index.html"
install -d -m 0755 "$site"
cp -a "$repo/public/." "$site/"
# Do not replace unrelated enabled virtual hosts.
for f in /etc/nginx/sites-enabled/*; do
    [ -e "$f" ] || continue
    case "$f" in
        /etc/nginx/sites-enabled/default|/etc/nginx/sites-enabled/tt-website) ;;
        *) echo "Unrelated nginx site: $f" >&2; exit 1 ;;
    esac
done
install -m 0644 templates/nginx-website.conf /etc/nginx/sites-available/tt-website
rm -f /etc/nginx/sites-enabled/default
ln -sfn /etc/nginx/sites-available/tt-website /etc/nginx/sites-enabled/tt-website
nginx -t
systemctl unmask nginx.service
systemctl enable nginx.service
if systemctl is-active --quiet nginx.service; then
    systemctl reload nginx.service
else
    systemctl start nginx.service
fi
curl -fsS --max-time 10 http://127.0.0.1:8080/ -o /dev/null
if ! grep -Eq '^\[reverse_proxy\][[:space:]]*$' "$vpn"; then
    # TOML parser also detects noncanonical section syntax.
    if python3 -c 'import sys,tomllib; sys.exit(0 if "reverse_proxy" in tomllib.load(open(sys.argv[1],"rb")) else 1)' "$vpn"; then
        echo "Reverse proxy already configured"
    else
        backup=$(mktemp /opt/trusttunnel/vpn.toml.website.XXXXXX)
        cp -a "$vpn" "$backup"
        printf '\n[reverse_proxy]\nserver_address = "127.0.0.1:8080"\npath_mask = "/"\nh3_backward_compatibility = false\n' >> "$vpn"
        if ! systemctl restart trusttunnel.service || ! systemctl is-active --quiet trusttunnel.service; then
            cp -a "$backup" "$vpn"
            systemctl restart trusttunnel.service
            exit 1
        fi
    fi
fi
systemctl start tt-firewall-watch.service
systemctl is-active --quiet trusttunnel.service
echo "WEBSITE READY (local origin; verify public HTTPS separately)"
