.DEFAULT_GOAL := help
.PHONY: help preflight deps check version
help:
	@printf '%s\n' 'preflight  Check supported environment' 'deps       Install missing dependencies' 'check      Check environment and tools' 'version    Show project revision'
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
