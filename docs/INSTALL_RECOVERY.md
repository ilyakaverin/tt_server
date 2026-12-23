# Recovering a failed fresh installation

For `make install-caddy`, go directly to [Caddy staging](#caddy-staging). The standalone reset can disrupt unrelated services on a shared host.

Use this procedure only on the dedicated host where a fresh install failed. If the installer refused an existing service, directory or firewall table, establish ownership before changing anything. Never use cleanup to upgrade a working server. Keep an independent SSH session and provider console available.

## Decide whether to retry

1. Wait for the installer and package operations to finish. Record the last failed step. Check `systemctl status trusttunnel.service`, `journalctl -u trusttunnel.service -b`, `systemctl list-timers --all`, `certbot certificates` and `nft list tables` locally. Keep logs and credentials private.
2. If preflight failed before storage preparation, correct the reported problem and rerun `make check`. No project cleanup is needed if no project state was created. For a package failure, finish package configuration and confirm `dpkg --audit` is clean before repeating bootstrap.
3. Compare public A records with `ip -4 addr` on the default interface. Check for stale AAAA records, local hosts overrides, split DNS, proxies or NAT. The installer expects directly assigned public IPv4. Verify inbound TCP 80 from outside the VPS for HTTP-01 and ensure TCP/UDP 443 are available. Local resolution does not establish external reachability.
4. If installation completed but a subsequent check failed, use `make doctor` and investigate the failing component before considering a reset. If configuration generation, firewall activation, Certbot or service provisioning stopped midway, use the scoped reset below. The installer does not resume a partial installation.

**Certificate budget.** Only Certbot requests a certificate. After a deployment failure, inspect the existing lineage before attempting another issuance. A valid matching certificate can be reused. Let's Encrypt normally allows five certificates per exact identifier set in seven days across accounts, replenishing one slot about every 34 hours. Deleting a certificate does not restore capacity. Check the [current limits](https://letsencrypt.org/docs/rate-limits/) and any retry time before attempting issuance again.

## Scoped reset

Work as root. Skip missing objects. Stop if a command fails unexpectedly or a file belongs to another installation. Take a private server snapshot first where available. Restore a known pre-install snapshot instead if ownership is uncertain.

1. Compare installed units with the checkout in /opt/tt-server/systemd. Disable and stop only the installed project timers with `systemctl disable --now UNIT`, one at a time. These are tt-update.timer, tt-firewall-watch.timer and tt-cert-reconcile.timer. Let corresponding jobs and any running Certbot renewal finish. Use `systemctl stop UNIT` for any remaining project jobs. Do not disable shared Certbot infrastructure.
2. Disable and stop trusttunnel.service if installed. Verify no trusttunnel_endpoint process is running and check `ss -lntup`. Do not remove any filter while the endpoint is running.
3. Create a private recovery directory with `umask 077`, then `recovery=$(mktemp -d /root/tt-recovery.XXXXXXXX)` and `echo "$recovery"`. Keep this shell open. Move the project deploy hook /etc/letsencrypt/renewal-hooks/deploy/tt-cert-deploy.sh there if installed by this attempt. Move only matching project unit files from /etc/systemd/system into the same directory. The complete list is trusttunnel.service, tt-firewall-watch.service, tt-firewall-watch.timer, tt-firewall-stop.service, tt-update.service, tt-update.timer, tt-cert-reconcile.service and tt-cert-reconcile.timer. Run `systemctl daemon-reload`. Confirm `systemctl show -p LoadState --value trusttunnel.service` returns `not-found`. If a different unit appears, investigate it before proceeding.
4. Inspect `nft list table inet tt_filter`. Only if this failed attempt created it and the endpoint is stopped, remove that table with `nft delete table inet tt_filter`. Preserve all unrelated firewall rules, SSH access and the host firewall. Never flush the ruleset.
5. Quarantine only directories created by the failed attempt. Run each applicable line individually after verifying the recovery directory. Keep /opt/tt-server and /var/backups/tt-server intact.

   ```sh
   mv /opt/trusttunnel "${recovery:?}/endpoint"
   mv /etc/tt-server "${recovery:?}/configuration"
   mv /var/lib/tt-server "${recovery:?}/state"
   mv /var/cache/tt-server "${recovery:?}/cache"
   ```

6. Keep a compatible trusttunnel system user and group for reuse. Check `getent passwd trusttunnel` and `id trusttunnel` for a non-root UID, primary group trusttunnel and shell /usr/sbin/nologin. If a partial account must be removed, verify it was created by this attempt and has no other processes or dependents. Use `userdel trusttunnel` without home deletion, then `groupdel trusttunnel` only if the dedicated group remains unused.
7. Prefer retaining a valid Certbot lineage matching the hostname and default path. Choose to keep the existing certificate if offered. For a wrong or abandoned lineage created by this attempt, verify no service references it and use `certbot delete --cert-name NAME` with the exact name from `certbot certificates`. Never manually delete files from /etc/letsencrypt. For older installations, preserve any wizard-generated certificate with the quarantined endpoint.
8. Correct the original failure. From /opt/tt-server run `make check`, then `make install` once. Verify `make doctor`, `make status`, the timers, external TLS and actual client traffic. Protect quarantined secrets until recovery is confirmed, then apply your private backup retention policy.

## Caddy staging

The standalone reset above does not apply to Caddy staging. A failure during package installation can leave installed dependencies. Check dpkg --audit and the package history. A failure during unpacking can leave /opt/trusttunnel. Repeated staging intentionally refuses that path. Only quarantine that directory if it is known to belong to this staging attempt and no endpoint service or process uses it. Leave Caddy, SSH, the relay, shared packages and firewall untouched. The project lock cannot exclude external socket or filesystem changes, so recheck ownership and ports before future activation.

Caddy staging can leave a private .tt-unpack.* directory after interruption, a partially populated endpoint directory containing credentials, and the dedicated account. Inspect ownership privately and preserve these files when diagnosing failure. Do not remove shared accounts or start the endpoint without certificates and the filter. A completed staging step intentionally leaves certs empty.

Caddy staging also creates the storage directories and firewall.json. This file alone does not mean the filter is active. Preserve unrelated tables and lists. Before a fresh retry, quarantine only files known to be from the interrupted staging attempt, including its firewall.json.

After [Caddy staging](INSTALL_CADDY.md), verify the original Caddy service and relay independently. The target never replaces the Caddy binary or its configuration. If either changed, investigate separately before retrying. Do not run the relay installer as a rollback procedure. It can replace an L4-enabled binary with stock Caddy. A later live cutover requires a separate, tested rollback procedure.

### Interrupted Caddy certificate deployment

Wait for the certificate job to finish. Check the service state and the last deployment result before retrying. A crash can leave a private .pair-* staging directory or a stopped endpoint. Do not select a pair by timestamp alone. Preserve the active directory and the private cert-* backups. Never print key contents. A normal failed readiness check triggers an attempted exchange back to the old pair. A failed stop, exchange or restart can require manual recovery.

For recovery on an already provisioned endpoint, keep it stopped and prevent concurrent certificate jobs. Validate the candidate chain, hostname, dates and key match before restoring a complete pair. Use the documented root:trusttunnel permissions. Verify the configured listener and firewall before resuming service, then check the served certificate. An unchanged pair does not start a stopped endpoint. Keep a staging-only host stopped. Do not change relay keys or restart Caddy.

### Return to stock Caddy after an L4 switch

This is a recovery checklist for a future approved window. Stage 4 rehearses process replacement only. Stage 6 requires a separately tested timed rollback and independent SSH and console access. A stop and start can drop active relay connections.

1. Before switching, identify the actual executable, Caddyfile, working directory, imports, service environment, capabilities, unit and overrides. Save the original binary and matching files with ownership, modes, ACLs and extended attributes in a private root-only directory. Record SHA-256 values and the original service state. Preserve certificate storage in place. Validate the saved configuration with the saved binary, original environment and matching import layout. Abort if any input is missing or changed. Keep the saved pair until acceptance.
2. Trigger recovery on validation or start failure, incorrect listeners, relay failure, loss of management access or failed acceptance. Leave the rollback timer armed. Exclude concurrent updates. Keep the VPN stopped during recovery and retain its filter. Keep the existing SSH session open. Do not change unrelated firewall rules, proxy services or certificate state.
3. Stop Caddy before replacing either file. Verify the backup hashes. Stage copies beside their destinations with original metadata, restore any changed imports and service overrides, then rename each file into place. Two renames are not atomic together. After interruption keep Caddy stopped and restore the entire saved set again. Reload systemd unit definitions only if they changed. Recheck hashes, file capabilities and service permissions. Validate the restored Caddyfile with the restored executable under the original service environment before starting. Stock Caddy rejects the L4 block.
4. Start the original service and check the actual executable and TCP 80/443 ownership. Check that the added 8444 listener is gone. Verify the public relay certificate, HTTPS, a fresh Telegram connection, SSH from another session and the original firewall baseline. If a check fails, use the console to diagnose the saved configuration and service logs. Keep a failed VPN stopped. Disarm the timer only after confirmed recovery. Preserve the backup for review.

The [isolated rehearsal](../tests/caddy_rollback.sh) uses temporary files, a standard-module build and a synthetic relay. It does not install a timer or exercise live systemd recovery.
