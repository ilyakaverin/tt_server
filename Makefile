.DEFAULT_GOAL := help
.PHONY: help preflight deps check version install-trusttunnel website
help:
	@printf '%s\n' 'preflight  Check supported environment' 'deps       Install missing dependencies' 'check      Check environment and tools' 'version    Show project revision' 'install-trusttunnel  Install official endpoint and run setup wizard' 'website    Configure optional static website'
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
