# tt_server

Install and manage a TrustTunnel VPN endpoint with systemd, automatic TLS certificate renewal and server-side destination IP filtering.

**[0.1.0-alpha](docs/RELEASE_NOTES_v0.1.0-alpha.md) · Experimental.** The complete standalone installation has not been verified on a clean VPS. Try it on a disposable server first.

## Choose your installation path

| Server state | Start here | Expected result |
| --- | --- | --- |
| New VPS with TCP 80, TCP 443 and UDP 443 free | [Standalone installation](#standalone-installation) | A running VPN with automatic startup |
| Caddy already owns TCP 80 and 443 | [Prepare an endpoint beside Caddy](#prepare-an-endpoint-beside-caddy) | A stopped local endpoint awaiting certificates, routing and activation |
| TrustTunnel is already installed | [Management](#management) or [updating an existing checkout](#updating-an-existing-checkout) | Keep the current installation |
| A previous installation stopped halfway | [Recovery guide](docs/INSTALL_RECOVERY.md) | Identify the failed step before retrying |

## Requirements

- Ubuntu 24.04 LTS, Ubuntu 26.04 LTS or Debian 13 on x86_64 with systemd and root access.
- A public IPv4 address assigned directly to the single default IPv4 interface, working DNS and outbound HTTPS.
- A dedicated lowercase hostname such as `vpn.example.com`. Replace it with your own hostname throughout. Enter only the hostname, without `https://`, a port or a trailing dot.
- Keep a second SSH session and the provider console available. Preserve SSH access when changing host or provider firewall rules. This project does not configure a general host firewall.

## Standalone installation

Run the following steps as root in the same Bash session on a fresh VPS.

### 1. Point the domain at the VPS

Create a DNS **A** record for the VPN hostname pointing directly at the public IPv4 address. Disable DNS proxying for this record. Check public DNS from another network and correct any stale AAAA records.

Allow inbound **TCP 80** for certificate issuance and renewal, **TCP 443** for HTTP/2 and **UDP 443** for HTTP/3. Check both the provider firewall and the host firewall.

### 2. Download the project and install dependencies

```sh
apt-get update
apt-get install -y git ca-certificates
git clone https://github.com/ilyakaverin/tt_server.git /opt/tt-server
cd /opt/tt-server
sh bootstrap.sh
```

Keep the checkout at `/opt/tt-server`. The installer and systemd services use this path. Bootstrap checks the OS, installs missing tools and runs `make check`. Wait for **`Bootstrap complete`** before continuing.

If cloud-init is present, preflight waits for it. Exit code 2 produces a warning. Review `cloud-init status --long` for recoverable errors. Other nonzero codes stop preflight.

### 3. Check DNS and port availability

```sh
VPN_HOST=vpn.example.com
ip -4 route show default
ip -4 addr show scope global
getent ahostsv4 "$VPN_HOST"
python3 -m lib.install_network "$VPN_HOST"
ss -H -ltn 'sport = :80 or sport = :443'
ss -H -lun 'sport = :443'
```

Every IPv4 answer must belong to the default interface. The Python check succeeds silently. Both `ss` commands should print nothing. If a port is busy, identify its owner before proceeding. These local checks cannot verify inbound access from the internet.

### 4. Install TrustTunnel and obtain the certificate

```sh
make install
```

1. At `VPN hostname`, enter the same lowercase name you checked in step 3.
2. At `VPN username`, enter a username without a colon. Use this name again in step 6.
3. Enter a strong password twice at the hidden prompts. Save it privately.
4. If Certbot asks for an email address or agreement to the Let's Encrypt terms, answer in the terminal. Keep TCP 80 reachable for HTTP-01.

The installer verifies the TrustTunnel 1.3.1 archive and pinned installer against [the recorded hashes](config/trusttunnel.sha256). It generates the configuration directly, with authenticated TCP and UDP listeners on `0.0.0.0:443`, direct forwarding and private network access disabled. The project creates the service account and applies the destination filter before requesting a certificate.

Certbot handles both issuance and renewal. The installer calls `certbot certonly` once and keeps a matching certificate that is not due for renewal. It verifies and deploys the certificate and key before starting the endpoint. Do not run the upstream setup wizard or install the upstream service template.

Wait for **`INSTALL OK`**. If the command fails, record the last error and follow the [recovery guide](docs/INSTALL_RECOVERY.md). The installer cannot resume a partial installation.

### 5. Verify the server

```sh
cd /opt/tt-server
make status
make doctor
systemctl is-enabled trusttunnel.service
```

Expect an active endpoint, successful diagnostics and `enabled`. If a check fails, run `make logs` and inspect the [diagnostic notes](#list-refresh-diagnostics). Keep logs private.

### 6. Connect a client

In a private terminal, replace `alice` with the username you created. If you opened a new shell, set `VPN_HOST` again first.

```sh
cd /opt/trusttunnel
./trusttunnel_endpoint vpn.toml hosts.toml -c alice -a "$VPN_HOST"
cd /opt/tt-server
```

Copy only the `tt://` link into the TrustTunnel client. **The link contains credentials.** Keep it out of screenshots, logs and support tickets.

Connect from another network, open a public website and check that the visible IP matches the server’s expected exit IP. A running service alone does not confirm that traffic crosses the tunnel. After a successful test, run `make backup` and store a protected copy off the server.

## Prepare an endpoint beside Caddy

Use a disposable test host. Keep Caddy running and choose a separate VPN hostname. Follow the [Caddy staging guide](docs/INSTALL_CADDY.md) and the [requirements](#requirements). Skip the standalone installation steps.

### 1. Check Caddy and the local ports

Run as root with Git, Make, Bash, `ss` and `nft` available.

```sh
systemctl show caddy.service -p ActiveState -p MainPID
ss -H -ltnp 'sport = :80 or sport = :443'
ss -H -ltn 'sport = :8443 or sport = :8444'
```

The active Caddy main process must own both TCP 80 and 443 exclusively. The last command should print nothing. Keep TCP 8443 and 8444 closed to public traffic.

### 2. Prepare the checkout

If you already have a trusted, root-owned checkout at `/opt/tt-server`, skip this step.

```sh
git clone https://github.com/ilyakaverin/tt_server.git /opt/tt-server
```

### 3. Stage and verify the endpoint

```sh
cd /opt/tt-server
make install-caddy
```

Enter the VPN hostname, a username without a colon and a nonblank password. Confirm the password. Wait for **`CADDY STAGED`** and run the [staging checks](docs/INSTALL_CADDY.md#verify-the-stopping-point).

**Stop here.** The local HTTP/2 endpoint is configured for `127.0.0.1:8443`. Certificate issuance, Caddy L4 routing, live filtering and service activation remain separate steps. Full diagnostics can fail until activation. See the [integration plan](docs/CADDY_L4_PLAN.md), [progress log](docs/PROGRESS.md) and [Caddy recovery](docs/INSTALL_RECOVERY.md#caddy-staging).

## Optional website for standalone mode

`make website` installs nginx on loopback port 8080 and serves the project's predefined static website repository via the endpoint reverse proxy.

Website setup waits about ten seconds for both TCP and UDP listeners owned by the endpoint main process. It checks readiness again after the watchdog check. If a newly added reverse proxy section prevents startup, setup restores the previous vpn.toml, attempts one restart and verifies the listeners. The command still exits with an error after a successful recovery. Check the service journal if recovery fails.

This rollback covers vpn.toml only. nginx, installed packages and website files can remain changed. A failed watchdog check or final readiness check ends setup without another restart. Inspect `make doctor` and verify public HTTPS separately.

## Management

Run from /opt/tt-server as root.

| Command | Purpose |
| --- | --- |
| make check-webroot | Prepare and probe the [local HTTP-01 route](docs/INSTALL_CADDY.md#optional-http-01-check-on-a-disposable-host) without certificate issuance |
| make install-caddy | Prepare a local endpoint on a disposable Caddy host only |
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

### Caddy diagnostics

Run `make status` as root for the local service summary and `make doctor` for checks that return a failure code. In Caddy mode both inspect TCP 127.0.0.1:8443 and probe 127.0.0.1:443 using the configured VPN hostname as SNI. They require Caddy ownership of TCP 443, a system-trusted certificate matching the hostname and deployed leaf, and h2 negotiation. Configure Caddy to accept local connections too. Until activation these checks can report missing services and certificates. Confirm public reachability and tunneled traffic separately with an off-host client.

## Updating an existing checkout

Wait for any installation, package, backup, website, certificate and list jobs to finish before switching to this revision. Earlier scripts lock files in /run/lock and new scripts use /run/tt-server. Jobs from different revisions do not share these locks.

The temporary feed worker needs read and directory traversal access to /opt/tt-server, its Python modules and config/sources.json. Keep the checkout root-owned and non-writable by other users. Keep /opt/trusttunnel and the private state directories restricted. Check `make check` and `make update` after migration. The installed systemd unit requires a separate update as described below. Test the new sandbox and temporary worker on a disposable target before production rollout.

## Service identity

Do not install the upstream trusttunnel.service.template. It can run the endpoint as root outside the UID filter. Use the project unit at /etc/systemd/system/trusttunnel.service with the default system.slice, the mandatory firewall startup command and no drop-ins. Even unrelated drop-ins or child cgroups fail the check.

Before updating an existing checkout, inspect `systemctl cat trusttunnel.service` and `systemctl show --all -p User,FragmentPath,DropInPaths,ExecStartPre,MainPID,ControlGroup trusttunnel.service`. The timer runs code from the checkout. The next watchdog check can stop the endpoint if the unit differs or process identity cannot be verified. After correcting the unit, reload systemd, start the endpoint and run `make doctor`.

## Forwarding and interface checks

Keep forwarding set to direct and leave private network connections disabled. Installation checks vpn.toml before creating firewall.json. The same check runs in `make doctor`. TrustTunnel 1.3.1 defaults to direct forwarding and disabled private network access when the fields are omitted. For an explicit configuration, set `allow_private_network_connections = false` at the top level and use the empty `[forward_protocol.direct]` table. The optional loopback website remains supported.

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

For Caddy, keep loopback connection tracking enabled and retain the existing relay firewall. See the [local filter](docs/ARCHITECTURE.md#local-caddy-filter).

For standalone mode, keep connection tracking enabled in both directions for TCP and UDP port 443. Do not apply `notrack` to endpoint traffic. Preserve the conntrack mark bit `0x40000000`. A client in a blocked range can lose a delayed QUIC reply after a long idle period. See [UDP tracking limitations](docs/SECURITY.md#udp-tracking-and-idle-clients).

The project unit uses `PartOf=nftables.service` and `After=nftables.service`. A systemd stop of nftables also stops the endpoint first. A restart of nftables schedules a restart of a running endpoint, whose startup gate restores and checks the filter before launching TrustTunnel. Starting TrustTunnel does not pull in nftables.service. After a separate stop and start of nftables, start TrustTunnel explicitly and run `make doctor`.

**Avoid global flushes.** Neither `systemctl reload nftables` nor a direct `nft -f` runs the endpoint stop sequence. A configuration containing `flush ruleset` can remove tt_filter and unrelated rules while traffic is flowing. The watchdog reacts only after detection. Replace only the host firewall's own table in a single transaction using a scoped `destroy table` and recreation. Preserve SSH access and leave project tables untouched.

Existing installations need the updated unit installed and systemd reloaded. Review local differences first. From /opt/tt-server as root, after reconciling any customizations:

```sh
install -m 0644 systemd/trusttunnel.service /etc/systemd/system/trusttunnel.service
systemctl daemon-reload
systemctl show trusttunnel.service -p After -p PartOf -p StartLimitIntervalUSec -p StartLimitBurst -p TimeoutStopUSec
make doctor
```

## List refresh diagnostics

Run `make doctor` to check the last refresh, active list age and persistent enablement and activity of the watchdog, update, Certbot and certificate reconciliation timers. The age limit defaults to 72 hours. To change it, set the optional positive integer field `max_list_age_hours` in /etc/tt-server/firewall.json. A verified unchanged download renews freshness. Until the first tracked update, doctor uses the active pointer's modification time. After upgrading, run `make update` to establish a fresh record.

A failure or incomplete refresh makes doctor fail. If an update is running, repeat diagnostics after it finishes. Inspect `journalctl -u tt-update.service` for scheduled failures or the manual command output. Check the source changes before overriding a relative rejection. `make update FORCE=1` downloads the current feeds again and skips only the 25% coverage and factor-of-two prefix count comparisons. It still checks absolute limits, protected addresses, integrity and firewall state. The override is logged to stderr and syslog under tt-update. It does not change the scheduled command. Run `make doctor` again afterward.

## Maintenance

The update timer refreshes lists daily around 04:00 UTC with randomized delay. The watchdog checks endpoint identity and the live filter approximately every 30 seconds. After a systemctl show timeout the watchdog retries once per cycle with a two-second timeout. The reads share a 12-second deadline within the 15-second unit timeout. A failed check requests shutdown if the same instance is still active or systemd properties cannot be read. If the endpoint is no longer active or has restarted, the journal shows `FIREWALL CHECK SKIPPED` and the next timer run checks the active instance. Certbot renews the certificate and invokes the deployment hook. The persistent tt-cert-reconcile.timer retries deployment at 02:00 and 14:00 UTC. An unchanged pair does not restart the endpoint. After a certificate change on a running endpoint, deployment waits about ten seconds for the active service and its configured listeners (local TCP for Caddy, TCP and UDP for standalone). Unrelated website or environment failures do not trigger rollback. The doctor command separately checks for a Certbot fullchain mismatch and less than 21 days of validity. Check timer status with `systemctl list-timers --all` and inspect journals on failure.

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

IP filtering is not complete domain/service filtering and does not provide direct-routing fallback. Shared CDN addresses may cause overblocking or missed destinations. The watchdog is reactive, not an instantaneous fail-closed mechanism. Clean installation across supported releases, broader protocol testing, base host firewall, stronger runtime isolation, automatic core upgrade, automated restore and renewal/update failure testing remain pending.

See [architecture](docs/ARCHITECTURE.md), [security](docs/SECURITY.md) and [review journal](docs/REVIEW.md).

### Caddy certificate deployment

The certificate hook supports a first VPN pair and replacement on the staged local layout. See [permissions](docs/SECURITY.md#caddy-mode-certificate-boundary), [deployment behavior](docs/ARCHITECTURE.md#caddy-mode-certificate-deployment) and [interruption recovery](docs/INSTALL_RECOVERY.md#interrupted-caddy-certificate-deployment). Staging does not register a renewal hook or activate services.
