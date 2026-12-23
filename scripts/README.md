# Installation and maintenance scripts

Use the [top-level Make targets](../README.md) from /opt/tt-server. The scripts below are implementation steps. Running one in isolation can leave a partial installation.

| Script | Responsibility |
| --- | --- |
| preflight.sh | Check privileges, distribution, systemd, package state and cloud-init |
| lock-path.sh | Prepare a private runtime lock path for shell or Python callers |
| dependencies.sh | Install missing distribution packages under a lock |
| install.sh | Check conflicts before and after dependencies. Standalone generates TOML, activates the filter, calls Certbot once, deploys the pair and starts the managed services. --caddy stages the verified endpoint, local configuration and account without activation |
| prepare-storage.sh | Create private state, cache, configuration and backup directories |
| install-endpoint.sh | Verify both downloads and unpack the pinned endpoint into a new directory |
| endpoint-user.sh | Require a real directory and regular endpoint binary, reject symlinks, allow pending certificates only for Caddy staging, prepare the non-login account and check file access |
| fetch-lists.sh | Build a new candidate directory without changing the active filter |
| firewall-ready.sh | Run initial activation or startup restoration and verification |
| cert-deploy.sh | Deploy a managed Certbot certificate through the Python module |
| website.sh | Set up the optional static nginx origin and reverse proxy |

The low-level `make install-trusttunnel` target only unpacks the verified release. Use `make install` for the full standalone flow. The [recovery guide](../docs/INSTALL_RECOVERY.md) covers interrupted installations. Backups and diagnostics run as [Python modules](../lib/README.md).
