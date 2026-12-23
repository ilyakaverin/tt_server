# Architecture

Both modes use the official TrustTunnel installer. Both modes generate authenticated TOML directly. The installer pins endpoint 1.3.1 and the upstream script commit, checks both SHA-256 digests in a private temporary directory and passes the verified archive to the script with -p. No independent release-signature verification is implemented.

The endpoint runs under a dedicated non-root UID with CAP_NET_BIND_SERVICE. nftables OUTPUT rules filter destination IPv4/IPv6 ranges for that UID, with a conntrack-marked ingress-reply exemption in standalone mode. The host resolver remains unchanged. ICMP and broader protocol coverage remain unverified.

## Storage

- /opt/tt-server: management source
- /opt/trusttunnel: endpoint and configuration
- /etc/tt-server: firewall configuration
- /var/lib/tt-server/lists: verified snapshots and active pointer
- /var/cache/tt-server: temporary downloads
- /var/backups/tt-server: private backups

## Lists and lifecycle

Feeds: ipverse country and geo lists and XTLS in-ru. Validate, normalize and merge CIDRs, reject empty/default routes and suspicious changes, stage content-addressed snapshots, apply both families in one nftables transaction, retain the last-good pointer. Kernel and disk updates are not jointly atomic; recovery uses the verified active snapshot.

The endpoint service restores and verifies filtering before startup. The watchdog reads ActiveState and InvocationID together before checking identity and the live table. It skips non-active units. On a check error it reads both properties again. A non-active unit or a different invocation makes the result stale, so the watchdog logs a skip and exits successfully. A new instance runs its own startup gate and the timer checks it on the next pass. An unchanged active invocation or unreadable properties trigger the existing OnFailure stop. The update timer refreshes lists daily. In standalone mode, Certbot standalone HTTP-01 and a deploy hook manage certificate replacement. A persistent twice-daily timer retries the same deployment under the certificate lock. Rollback after restart depends on endpoint readiness, including the listeners required by the configured mode and owned by MainPID. This does not verify the externally served TLS chain. Optional nginx serves static files on loopback port 8080 through the endpoint reverse proxy.

## Installation

The experimental standalone installer checks prerequisites, writes the public TCP/UDP configuration, configures permissions and interface addresses, stages and activates lists, invokes Certbot once and publishes the first verified certificate pair by directory exchange, installs units, starts services and runs local diagnostics. No general host firewall or complete rollback is implemented. Clean deployment and external reachability tests are pending.

[Caddy staging](INSTALL_CADDY.md) uses the same installation lock. It generates a local authenticated HTTP/2 profile and prepares the account and firewall metadata. It exits before the list, certificate or unit installation steps. The [routing decision](adr/0002-caddy-l4.md) describes the intended public entry point. Local diagnostics verify the configured SNI, trust chain, leaf and h2 on demand. The watchdog checks the local profile policy without making TLS connections.

## Backup and firewall concurrency

The guard, statistics and backup readers share the list lock. Writers still require exclusive access. Backup copies the verified active pointer, manifest and both address lists to a private staging directory under the backup root. It releases the list lock before rechecking the copy, compressing and reading back the archive. A later update can change the live snapshot while the archive retains the earlier consistent pair. The separate certificate lock still serializes backup and certificate deployment. Slow writers or resource exhaustion can still delay watchdog checks.

## Retention

A change of the active snapshot records the former identifier in a separate previous pointer before replacing active. The two pointer writes are individually atomic. The previous pointer is for retention only. Recovery still follows the verified active pointer.

After a successful refresh, cleanup attempts a nonblocking exclusive list lock. A busy lock or pending transaction defers removal. Snapshot pruning waits for a verified, distinct previous pointer, so an upgraded store without one retains snapshot history until its next change. Other snapshots are ranked by directory modification time. Abandoned .stage-* directories use a separate age threshold. A short time budget between removals limits lock contention.

Certificate and archive cleanup share the certificate lock. Grace periods use directory modification time for certificate pairs and staging directories. Archives are ordered by the UTC timestamp in the generated filename, with the new publication always protected. Backup cleanup follows read-back, publication and directory synchronization. Removal is limited to expected project names and layouts. Symlinks, multiply linked files, unexpected contents and unsafe permissions are skipped. Keep independent copies outside managed storage. Normal filesystem deletion does not guarantee secure erasure.

## Local Caddy filter

The managed port in firewall.json selects the filter layout for activation, live comparison and recovery. Caddy staging stores port 8443 alongside the default interface and its addresses for drift checks and feed validation. This mode has only an output chain. TCP replies from 127.0.0.1:8443 to 127.0.0.1 on lo require both the service UID and conntrack reply direction. No ingress mark is set or trusted. The existing UID destination drops follow the exception. Set updates retain the chains. The existing watchdog failure action targets only trusttunnel.service.

## Caddy-mode certificate deployment

The certificate hook selects the local layout from the managed port. It can populate an empty certs directory while the endpoint is stopped. A changed pair gets a private backup under /var/backups/tt-server before any service stop. A verified unchanged pair skips service operations. Only an initially active endpoint is stopped and restarted. If local readiness fails, deployment attempts to stop the endpoint, restore the previous pair and check readiness again. The original deployment still reports failure.

Linux renameat2 with RENAME_EXCHANGE swaps two directories on one filesystem. Python calls libc through standard-library ctypes because os.replace cannot replace a nonempty directory. Unsupported filesystems fail without a two-file fallback. Caddy and its relay are outside this service lifecycle. Hook registration and renewal testing are separate from staging.
