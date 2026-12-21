# Prepare TrustTunnel beside Caddy

**Disposable test host only.** This procedure ends with a stopped, unprovisioned endpoint. It does not route public traffic. See [ADR 0002](adr/0002-caddy-l4.md) for the intended topology and [recovery](INSTALL_RECOVERY.md#caddy-staging) before retrying.

## Before staging

1. Use a supported x86_64 system with systemd and a trusted root-owned checkout of the integration branch at `/opt/tt-server`. Follow the [common requirements](../README.md#requirements). Have make, Bash, ss and nft available before starting. Do not run standalone bootstrap first.
2. Keep SSH and provider-console access. Confirm that the main process of the active `caddy.service` owns TCP 80 and 443 exclusively. TCP 8443 and 8444 must be free. No existing endpoint, managed filter table or active snapshot is supported.
3. Choose a separate lowercase VPN hostname. Its IPv4 answers must belong to the default interface. Check DNS externally too. The installer cannot determine whether a name is already assigned to a Caddy route.
4. Use a dedicated account for the endpoint. If a trusttunnel user or group already exists, confirm that no other service or login uses it.

## Stage once

As root on the disposable host, run the following commands. The target checks conflicts both before and after package installation. Package scripts can have side effects. Socket checks do not reserve ports.

```sh
cd /opt/tt-server
make install-caddy
```

Enter the VPN hostname, a username without a colon and a nonblank password. Confirm the password at the hidden terminal prompt. For automation, use protected stdin with one line each for hostname, username and password. Never include a password in shell arguments, logs or tracked files.

## Verify the stopping point

Expect `CADDY STAGED`. Check metadata without printing credentials.

```sh
stat -c '%U:%G %a %n' /opt/trusttunnel /opt/trusttunnel/{vpn,hosts,credentials}.toml
stat -c '%U:%G %a %n' /etc/tt-server/firewall.json
python3 -B -c 'from lib.caddy_endpoint import validate; validate()'
systemctl is-active caddy.service
```

Run the commands in Bash. Expect root:trusttunnel 750 for the endpoint directory, root:trusttunnel 640 for the three configuration files and root:root 600 for firewall.json on a standard root installation. The local validator exits silently on success. The certificate directory is empty. The firewall file records intent only.

**Stop here.** The target does not configure L4, provision certificates, activate lists, install units or start the VPN. Do not run the upstream wizard, copy the upstream service template, run `make website`, or follow the standalone install steps. Full diagnostics will report missing components at this stage. Continue only through the [remaining integration steps](CADDY_L4_PLAN.md).
