.DEFAULT_GOAL := help
.PHONY: help preflight deps check version install-trusttunnel website start stop restart status logs stats doctor update backup install
help:
	@printf '%s\n' 'install    Experimental fresh installation' 'preflight  Check supported environment' 'deps       Install missing dependencies' 'check      Check environment and tools' 'version    Show project revision' 'install-trusttunnel  Install official endpoint and run setup wizard' 'website    Configure optional static website' 'start      Start VPN' 'stop       Stop VPN' 'restart    Restart VPN' 'status     Show component status' 'logs       Show recent VPN logs' 'stats      Show firewall counters' 'doctor     Diagnose server health' 'update     Refresh IP lists' 'backup     Create local backup'
preflight:
	@sh scripts/preflight.sh
deps:
	@sh scripts/dependencies.sh
check: preflight
	@set -e; for cmd in make bash python3 curl gpg nft ip certbot gzip tar; do command -v "$$cmd" >/dev/null || { echo "Missing $$cmd" >&2; exit 1; }; done
	@echo 'Environment tools available'
version:
	@printf '%s\n' 'tt_server development (stage 3.2)'
	@if command -v git >/dev/null && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then git rev-parse --short HEAD; fi

install-trusttunnel: preflight
	@set -e; for f in trusttunnel_endpoint vpn.toml hosts.toml credentials.toml rules.toml certs; do if [ -e "/opt/trusttunnel/$$f" ] || [ -L "/opt/trusttunnel/$$f" ]; then echo 'Existing TrustTunnel installation or configuration; refusing to overwrite' >&2; exit 1; fi; done
	@bash -o pipefail -c 'curl -fsSL https://raw.githubusercontent.com/TrustTunnel/TrustTunnel/refs/heads/master/scripts/install.sh | sh -s -'
	@cd /opt/trusttunnel && test -x ./trusttunnel_endpoint && ./trusttunnel_endpoint --setup-wizard

website: preflight
	@bash scripts/website.sh

start:
	@systemctl start trusttunnel.service
	@systemctl is-active trusttunnel.service

stop:
	@systemctl stop trusttunnel.service

restart:
	@systemctl restart trusttunnel.service
	@systemctl is-active trusttunnel.service

status:
	@for unit in trusttunnel.service tt-firewall-watch.timer nginx.service; do printf '%s: ' "$$unit"; systemctl is-active "$$unit" || :; done
	@systemctl list-timers --all tt-firewall-watch.timer --no-pager

logs:
	@journalctl -u trusttunnel.service -n 50 --no-pager

stats:
	@python3 -m lib.firewall_stats

doctor:
	@python3 -m lib.doctor

update:
	@python3 -m lib.firewall_update

backup:
	@python3 -m lib.backup

install:
	@bash scripts/install.sh
