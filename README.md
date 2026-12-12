# tt_server

Minimal TrustTunnel endpoint management and server-side destination-IP filtering.

**Status: pre-alpha development.** Individual components have been exercised on an existing Ubuntu server; the integrated installer has not been tested on a clean VPS. Do not use it to upgrade an existing installation.

## Requirements

- Ubuntu 26.04 LTS or Debian 13, x86_64, systemd and root access.
- Public IPv4, a single default IPv4 interface, a domain pointing to the server, working DNS and outbound HTTPS.
- TCP 80 reachable for ACME HTTP-01; TCP/UDP 443 available for the endpoint.
- Configure host/provider firewall separately and preserve SSH access. The project does not configure a general host firewall.

## Experimental installation

On a fresh disposable VPS with Git installed, as root:

```sh
git clone https://github.com/ilyakaverin/tt_server.git /opt/tt-server
cd /opt/tt-server
sh bootstrap.sh
make install
```

Follow the official interactive TrustTunnel wizard: listen on 0.0.0.0:443, use one main hostname, default configuration and certificate paths, and configure credentials and a valid certificate. Enable TCP and UDP listeners. The installer uses the upstream installation script, then provisions the dedicated user, IP lists, nftables filter, Certbot and systemd services. It refuses an existing installation; interrupted installation may require manual recovery. Do not rerun blindly.

Optional website: `make website` installs nginx on loopback port 8080 and serves the project's predefined static website repository via the endpoint reverse proxy.

## Management

Run from /opt/tt-server as root.

| Command | Purpose |
| --- | --- |
| make help | Available commands |
| make check | Environment and tools |
| make version | Development revision |
| make start / stop / restart | Endpoint lifecycle |
| make status | Endpoint, watchdog and nginx status |
| make logs | Recent endpoint journal |
| make stats | Active snapshot counts and firewall counters |
| make doctor | Local health checks |
| make update | Refresh destination IP lists |
| make backup | Private local configuration archive |

Client configuration links can be generated with the official endpoint CLI from /opt/trusttunnel: `./trusttunnel_endpoint vpn.toml hosts.toml -c USER -a HOSTNAME`. Treat generated links as credentials.

## Maintenance

The update timer refreshes lists daily around 04:00 UTC with randomized delay. The watchdog checks the live filter approximately every 30 seconds and requests endpoint shutdown on failure. Certbot handles certificate renewal using a deploy hook. Check timer status with `systemctl list-timers --all` and inspect journals on failure.

Backups are stored under /var/backups/tt-server with mode 0600. They contain secrets, are not encrypted, and do not replace offsite backups. Automated restore is not implemented.

## Limitations and backlog

IP filtering is not complete domain/service filtering and does not provide direct-routing fallback. Shared CDN addresses may cause overblocking or missed destinations. The watchdog is reactive, not an instantaneous fail-closed mechanism. Clean installation on both target systems, broader protocol testing, base host firewall, stronger runtime isolation, automatic core upgrade, automated restore and renewal/update failure testing remain pending.

See [architecture](docs/ARCHITECTURE.md), [security](docs/SECURITY.md) and [review journal](docs/REVIEW.md).
