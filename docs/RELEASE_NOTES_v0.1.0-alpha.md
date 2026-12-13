# v0.1.0-alpha

First experimental milestone of tt_server: minimal TrustTunnel endpoint management with server-side IPv4/IPv6 destination-IP filtering.

## Included

- Dedicated non-root endpoint service account.
- nftables destination-IP filtering with verified IP-list snapshots.
- Periodic firewall watchdog and emergency endpoint stop.
- Scheduled IP-list refresh with last-good snapshot preservation.
- Certbot certificate renewal and TrustTunnel deploy hook.
- Optional static website via loopback nginx reverse proxy.
- Local diagnostics and private local backups.
- Experimental fresh-server installer and operational documentation.

## Important limitations

- Pre-release software. The integrated installer has not been tested on a clean VPS.
- Do not use the installer to modify an existing installation.
- Only Ubuntu 26.04 and Debian 13 x86_64 are intended targets; clean installation on both remains unverified.
- IP ranges are not equivalent to domain or service filtering; shared CDN ranges may cause overblocking or gaps.
- The watchdog is periodic and reactive, not an instantaneous fail-closed guarantee.
- The original alpha installer lacked version pinning. Post-audit main pins 1.3.1 and checks SHA-256 for the script and archive. Independent signature verification remains pending.
- Host/provider firewall configuration is separate; preserve SSH access and allow required TCP/UDP ports.
- Backups are local, unencrypted, contain secrets, and automated restore is not implemented.
- Core upgrades and automated restore are deferred to the backlog.

Use at your own risk. Review README.md, docs/ARCHITECTURE.md and docs/SECURITY.md before deployment.
