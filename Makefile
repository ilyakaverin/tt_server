.DEFAULT_GOAL := help
.PHONY: help check-webroot preflight deps check version install-trusttunnel website start stop restart status logs stats doctor update backup install install-caddy
help:
	@printf '%s\n' 'install    Experimental fresh installation' 'install-caddy  Stage verified endpoint beside existing Caddy (no activation)' 'check-webroot  Probe local VPN HTTP-01 route without issuance' 'preflight  Check supported environment' 'deps       Install missing dependencies' 'check      Check environment and tools' 'version    Show project version' 'install-trusttunnel  Install official endpoint and run setup wizard' 'website    Configure optional static website' 'start      Start VPN' 'stop       Stop VPN' 'restart    Restart VPN' 'status     Show component status' 'logs       Show recent VPN logs' 'stats      Show firewall counters' 'doctor     Diagnose server health' 'update     Refresh IP lists' 'backup     Create local backup'
preflight:
	@sh scripts/preflight.sh
deps:
	@sh scripts/dependencies.sh
check: preflight
	@set -e; for cmd in make bash python3 git curl openssl unshare runuser systemd-run nft ip certbot gzip tar sha256sum; do command -v "$$cmd" >/dev/null || { echo "Missing $$cmd" >&2; exit 1; }; done
	@echo 'Environment tools available'
version:
	@printf '%s\n' '0.1.0-alpha'

install-trusttunnel: preflight
	@bash scripts/install-endpoint.sh /opt/trusttunnel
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
	@python3 -m lib.caddy_health
	@systemctl list-timers --all tt-firewall-watch.timer --no-pager

logs:
	@journalctl -u trusttunnel.service -n 50 --no-pager

stats:
	@python3 -m lib.firewall_stats

doctor:
	@python3 -m lib.doctor

update:
ifeq ($(origin FORCE):$(FORCE),command line:1)
	@python3 -m lib.firewall_update --force
else
	@python3 -m lib.firewall_update
endif

backup:
	@python3 -m lib.backup

install:
	@bash scripts/install.sh

install-caddy:
	@bash scripts/install.sh --caddy

check-webroot:
	@python3 -B -m lib.acme_webroot
