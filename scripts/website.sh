#!/bin/bash
set -euo pipefail
cd /opt/tt-server
test "$(id -u)" = 0
systemctl is-active --quiet trusttunnel.service
lock_path=$(sh scripts/lock-path.sh website)
exec 9>>"$lock_path"
flock -x 9
vpn=/opt/trusttunnel/vpn.toml
site=/var/www/tt-website
repo=/opt/space-creating
# Refuse incompatible existing reverse proxy settings before changing services.
proxy=$(python3 - "$vpn" <<'PY'
import sys,tomllib
with open(sys.argv[1],"rb") as f:
    config=tomllib.load(f)
expected={"server_address":"127.0.0.1:8080","path_mask":"/","h3_backward_compatibility":False}
if "reverse_proxy" in config and config["reverse_proxy"] != expected:
    raise SystemExit("Existing incompatible reverse proxy configuration")
print("present" if "reverse_proxy" in config else "absent")
PY
)
if ! command -v git >/dev/null; then
    sh scripts/dependencies.sh
fi
if ! command -v nginx >/dev/null; then
    systemctl mask nginx.service
    apt-get -o Acquire::Retries=3 -o APT::Update::Error-Mode=any update
    DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=120 -o Acquire::Retries=3 install -y --no-install-recommends nginx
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
if [[ "$proxy" == absent ]]; then
    backup=$(mktemp "$vpn.website.XXXXXX")
    cp -a "$vpn" "$backup"
    staged=$(mktemp "$vpn.staged.XXXXXX")
    trap 'rm -f -- "$staged"' EXIT
    cp -a "$backup" "$staged"
    printf '\n[reverse_proxy]\nserver_address = "127.0.0.1:8080"\npath_mask = "/"\nh3_backward_compatibility = false\n' >> "$staged"
    mv -fT "$staged" "$vpn"
    if ! systemctl restart trusttunnel.service || ! python3 -m lib.endpoint_health; then
        echo "Endpoint failed after website configuration. Restoring $backup" >&2
        cp -a "$backup" "$staged"
        mv -fT "$staged" "$vpn"
        if [[ $(systemctl show -p Result --value trusttunnel.service) == start-limit-hit ]]; then
            systemctl reset-failed trusttunnel.service
        fi
        if systemctl restart trusttunnel.service && python3 -m lib.endpoint_health; then
            echo "Previous vpn.toml restored and endpoint listeners ready" >&2
        else
            echo "Previous vpn.toml restored but endpoint recovery failed. Check the service journal." >&2
        fi
        exit 1
    fi
else
    python3 -m lib.endpoint_health
fi
# A failed watchdog check must retain its stop action.
systemctl start tt-firewall-watch.service
python3 -m lib.endpoint_health
echo "WEBSITE READY (local origin; verify public HTTPS separately)"
