# tt_server

Current priority — [Caddy L4 integration](docs/CADDY_L4_PLAN.md) · [Progress](docs/PROGRESS.md)

Minimal TrustTunnel endpoint management and server-side destination-IP filtering.

**[0.1.0-alpha](docs/RELEASE_NOTES_v0.1.0-alpha.md) · Experimental.** Individual components have been exercised on an existing Ubuntu server; the integrated installer has not been tested on a clean VPS. Do not use it to upgrade an existing installation.

## Requirements

- Ubuntu 24.04 LTS, Ubuntu 26.04 LTS or Debian 13, x86_64, systemd and root access.
- Public IPv4, a single default IPv4 interface, a domain pointing to the server, working DNS and outbound HTTPS.
- Standalone mode requires TCP 80 reachable for ACME HTTP-01; TCP/UDP 443 available for the endpoint.
- Configure host/provider firewall separately and preserve SSH access. The project does not configure a general host firewall.

If cloud-init is installed, preflight waits for completion. Exit code 2 produces a warning and lets installation and diagnostics continue. Review recoverable errors with `cloud-init status --long`. Other nonzero codes fail preflight.

## Experimental Caddy staging

On a disposable host with the checkout at /opt/tt-server, root can run `make install-caddy` to install missing packages, unpack the verified endpoint and prepare a local HTTP/2 configuration. Use this target directly with make, ss and nft already available. Running bootstrap first would install packages before checking for conflicts.

Enter a dedicated VPN hostname resolving to this host, a username without a colon and a nonblank password. The terminal prompts twice with echo disabled. For automation, supply three lines through protected stdin. Do not put credentials in command arguments or logs. Staging creates a non-login trusttunnel account if missing, configures 127.0.0.1:8443 with HTTP/2 only, and leaves certs empty pending certificate deployment.

The active caddy.service main process must own TCP 80 and 443 exclusively. TCP 8443 and 8444 must be free. UDP 443 is unused by this mode. Checks run before and after package installation and do not reserve ports. The target stages firewall.json for port 8443 and leaves Caddy configuration alone and does not invoke the wizard, issue certificates, change firewall rules or start the VPN. Package scripts can have their own side effects. **CADDY STAGED is not a working VPN.** Do not follow up with standalone installation. See [recovery](docs/INSTALL_RECOVERY.md).

## Experimental installation

On a fresh disposable VPS with Git installed, as root:

```sh
git clone https://github.com/ilyakaverin/tt_server.git /opt/tt-server
cd /opt/tt-server
sh bootstrap.sh
make install
```

Enter the lowercase endpoint hostname at the preflight prompt and enter the same name in the wizard. Before and after the wizard, every IPv4 address returned by the system resolver must belong to the default interface. Check public DNS and TCP 80 separately. See [failed installation recovery](docs/INSTALL_RECOVERY.md) before retrying.

Follow the official interactive TrustTunnel wizard: listen on 0.0.0.0:443, use one main hostname, default configuration and certificate paths, and configure credentials and a valid certificate. Enable TCP and UDP listeners. The installer verifies both the TrustTunnel 1.3.1 Linux x86_64 archive and the commit-pinned upstream script against config/trusttunnel.sha256 before running the script with the local archive. Ignore the upstream service template instructions. The project then provisions the dedicated user, IP lists, nftables filter, Certbot and systemd services. It refuses an existing installation; interrupted installation may require manual recovery. Do not rerun blindly.

Optional website: `make website` installs nginx on loopback port 8080 and serves the project's predefined static website repository via the endpoint reverse proxy.

Website setup waits about ten seconds for both TCP and UDP listeners owned by the endpoint main process. It checks readiness again after the watchdog check. If a newly added reverse proxy section prevents startup, setup restores the previous vpn.toml, attempts one restart and verifies the listeners. The command still exits with an error after a successful recovery. Check the service journal if recovery fails.

This rollback covers vpn.toml only. nginx, installed packages and website files can remain changed. A failed watchdog check or final readiness check ends setup without another restart. Inspect `make doctor` and verify public HTTPS separately.

## Updating an existing checkout

Wait for any installation, package, backup, website, certificate and list jobs to finish before switching to this revision. Earlier scripts lock files in /run/lock and new scripts use /run/tt-server. Jobs from different revisions do not share these locks.

The temporary feed worker needs read and directory traversal access to /opt/tt-server, its Python modules and config/sources.json. Keep the checkout root-owned and non-writable by other users. Keep /opt/trusttunnel and the private state directories restricted. Check `make check` and `make update` after migration. The installed systemd unit requires a separate update as described below. Test the new sandbox and temporary worker on a disposable target before production rollout.

## Service identity

Do not install the upstream trusttunnel.service.template. It can run the endpoint as root outside the UID filter. Use the project unit at /etc/systemd/system/trusttunnel.service with the default system.slice, the mandatory firewall startup command and no drop-ins. Even unrelated drop-ins or child cgroups fail the check.

Before updating an existing checkout, inspect `systemctl cat trusttunnel.service` and `systemctl show --all -p User,FragmentPath,DropInPaths,ExecStartPre,MainPID,ControlGroup trusttunnel.service`. The timer runs code from the checkout. The next watchdog check can stop the endpoint if the unit differs or process identity cannot be verified. After correcting the unit, reload systemd, start the endpoint and run `make doctor`.

## Forwarding and interface checks

Choose direct forwarding in the wizard and leave private network connections disabled. Installation checks vpn.toml before creating firewall.json. The same check runs in `make doctor`. TrustTunnel 1.3.1 defaults to direct forwarding and disabled private network access when the fields are omitted. For an explicit configuration, set `allow_private_network_connections = false` at the top level and use the empty `[forward_protocol.direct]` table. The optional loopback website remains supported.

After a provider network change, run `make doctor`. It compares the default IPv4 interface and all its global-scope IPv4 and IPv6 addresses with /etc/tt-server/firewall.json. Inspect `ip -4 route show default` and `ip -j addr show` locally. If the change is intentional, verify DNS and list coverage, stop the endpoint, back up and correct the interface and addresses in firewall.json, then run `make start` and `make doctor`. Preserve the other fields and private file permissions. Check client connectivity afterward.

Diagnostics read the configuration on disk. They do not rewrite it or stop the service. After correcting an unsafe vpn.toml, restart the endpoint to apply the change and repeat diagnostics.

## Recovering from a restart loop

The endpoint allows five starts in 60 seconds, including manual starts. A failed start normally retries after three seconds. If systemd refuses another start with `start-limit-hit`, automatic retries stop. Inspect `journalctl -u trusttunnel.service -n 100 --no-pager` for the first failure. Check the startup gate and snapshot integrity before clearing the limit. Once the cause is fixed, run from /opt/tt-server as root:

```sh
systemctl reset-failed trusttunnel.service
make start
make doctor
```

All service stops, including watchdog stops and certificate restarts, allow ten seconds after SIGTERM before systemd escalates to SIGKILL for remaining processes. This interval excludes watchdog detection and job scheduling. Existing installations need the updated unit and daemon reload described below.

## Host firewall maintenance

Keep connection tracking enabled in both directions for TCP and UDP port 443. Do not apply `notrack` to endpoint traffic. Preserve the conntrack mark bit `0x40000000`. A client in a blocked range can lose a delayed QUIC reply after a long idle period. See [UDP tracking limitations](docs/SECURITY.md#udp-tracking-and-idle-clients).

The project unit uses `PartOf=nftables.service` and `After=nftables.service`. A systemd stop of nftables also stops the endpoint first. A restart of nftables schedules a restart of a running endpoint, whose startup gate restores and checks the filter before launching TrustTunnel. Starting TrustTunnel does not pull in nftables.service. After a separate stop and start of nftables, start TrustTunnel explicitly and run `make doctor`.

**Avoid global flushes.** Neither `systemctl reload nftables` nor a direct `nft -f` runs the endpoint stop sequence. A configuration containing `flush ruleset` can remove tt_filter and unrelated rules while traffic is flowing. The watchdog reacts only after detection. Replace only the host firewall's own table in a single transaction using a scoped `destroy table` and recreation. Preserve SSH access and leave project tables untouched.

Existing installations need the updated unit installed and systemd reloaded. Review local differences first. From /opt/tt-server as root, after reconciling any customizations:

```sh
install -m 0644 systemd/trusttunnel.service /etc/systemd/system/trusttunnel.service
systemctl daemon-reload
systemctl show trusttunnel.service -p After -p PartOf -p StartLimitIntervalUSec -p StartLimitBurst -p TimeoutStopUSec
make doctor
```

## Management

Run from /opt/tt-server as root.

| Command | Purpose |
| --- | --- |
| make help | Available commands |
| make check | Environment and tools |
| make version | Project version (0.1.0-alpha) |
| make start / stop / restart | Endpoint lifecycle |
| make status | Endpoint, watchdog, local listeners and mode-specific services |
| make logs | Recent endpoint journal |
| make stats | Active snapshot counts and firewall counters |
| make doctor | Local health checks |
| make update | Refresh destination IP lists |
| make update FORCE=1 | Accept a reviewed large relative change once |
| make backup | Private local configuration archive |

Client configuration links can be generated with the official endpoint CLI from /opt/trusttunnel: `./trusttunnel_endpoint vpn.toml hosts.toml -c USER -a HOSTNAME`. Treat generated links as credentials.

## List refresh diagnostics

Run `make doctor` to check the last refresh, active list age and persistent enablement and activity of the watchdog, update, Certbot and certificate reconciliation timers. The age limit defaults to 72 hours. To change it, set the optional positive integer field `max_list_age_hours` in /etc/tt-server/firewall.json. A verified unchanged download renews freshness. Until the first tracked update, doctor uses the active pointer's modification time. After upgrading, run `make update` to establish a fresh record.

A failure or incomplete refresh makes doctor fail. If an update is running, repeat diagnostics after it finishes. Inspect `journalctl -u tt-update.service` for scheduled failures or the manual command output. Check the source changes before overriding a relative rejection. `make update FORCE=1` downloads the current feeds again and skips only the 25% coverage and factor-of-two prefix count comparisons. It still checks absolute limits, protected addresses, integrity and firewall state. The override is logged to stderr and syslog under tt-update. It does not change the scheduled command. Run `make doctor` again afterward.

## Maintenance

The update timer refreshes lists daily around 04:00 UTC with randomized delay. The watchdog checks endpoint identity and the live filter approximately every 30 seconds. A failed check requests shutdown if the same instance is still active or systemd properties cannot be read. If the endpoint is no longer active or has restarted, the journal shows `FIREWALL CHECK SKIPPED` and the next timer run checks the active instance. Certbot renews the certificate and invokes the deployment hook. The persistent tt-cert-reconcile.timer retries deployment at 02:00 and 14:00 UTC. An unchanged pair does not restart the endpoint. After a certificate change on a running endpoint, deployment waits about ten seconds for the active service and its configured listeners (local TCP for Caddy, TCP and UDP for standalone). Unrelated website or environment failures do not trigger rollback. The doctor command separately checks for a Certbot fullchain mismatch and less than 21 days of validity. Check timer status with `systemctl list-timers --all` and inspect journals on failure.

For an existing project installation with the standard Certbot lineage and deploy hook, updating the checkout alone does not enable retries. After reviewing the new code, install the timer from /opt/tt-server as root. A pending certificate change can restart the running endpoint.

```sh
install -m 0644 systemd/tt-cert-reconcile.service systemd/tt-cert-reconcile.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now tt-cert-reconcile.timer
systemctl list-timers --all tt-cert-reconcile.timer
```

Backups are stored under /var/backups/tt-server with mode 0600. They contain secrets, are not encrypted, and do not replace offsite backups. Automated restore is not implemented.

## Development

Run `make version` for the project version and `git rev-parse --short HEAD` for the checkout revision. The pinned upstream endpoint has its own version. See the [test guide](tests/README.md) for local and privileged checks.

The [foundation decision](docs/adr/0001-foundation.md) explains the design. Directory guides cover [configuration](config/README.md), [scripts](scripts/README.md), [Python modules](lib/README.md), [systemd units](systemd/README.md) and [templates](templates/README.md).

## Local retention

Review [retention.json](config/retention.json) before updating an existing checkout. The next successful operation can remove older project files without a separate timer or confirmation. Save any archives you want to keep outside the managed directories first.

| Operation | Default retention |
| --- | --- |
| Successful list refresh, including unchanged data | Active and previous snapshots plus three other recent snapshots. Remove abandoned staging directories older than 24 hours. |
| Successful deployment of a changed certificate | Always keep the rollback pair created by this deployment. Remove earlier pairs older than seven days. |
| Successful `make backup` | Keep seven archives including the new one. |

Certificate age is checked only when a new pair is deployed. An unchanged reconciliation does not prune keys. Older keys can also remain inside backup archives. Cleanup warnings do not reverse successful operations. See [retention details](docs/ARCHITECTURE.md#retention) for skipped cases.

## Limitations and backlog

IP filtering is not complete domain/service filtering and does not provide direct-routing fallback. Shared CDN addresses may cause overblocking or missed destinations. The watchdog is reactive, not an instantaneous fail-closed mechanism. Clean installation on both target systems, broader protocol testing, base host firewall, stronger runtime isolation, automatic core upgrade, automated restore and renewal/update failure testing remain pending.

See [architecture](docs/ARCHITECTURE.md), [security](docs/SECURITY.md) and [review journal](docs/REVIEW.md).

### Caddy diagnostics

Run `make status` as root for the local service summary and `make doctor` for checks that return a failure code. In Caddy mode both inspect TCP 127.0.0.1:8443 and probe 127.0.0.1:443 using the configured VPN hostname as SNI. They require Caddy ownership of TCP 443, a system-trusted certificate matching the hostname and deployed leaf, and h2 negotiation. Configure Caddy to accept local connections too. Until activation these checks can report missing services and certificates. Confirm public reachability and tunneled traffic separately with an off-host client.
