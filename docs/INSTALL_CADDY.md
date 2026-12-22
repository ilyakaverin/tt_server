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

## Optional HTTP-01 check on a disposable host

Use this check after staging, separately from activation. It does not request a certificate. Leave the existing relay site and its certificate automation in Caddy. Review the [HTTP-only template](../templates/caddy-http01.caddy). In the test Caddyfile, add a top-level import with the dedicated VPN hostname in place of the reserved example name.

```caddyfile
import /opt/tt-server/templates/caddy-http01.caddy vpn.example
```

Validate and load the test configuration on the disposable host. From the staged checkout run `make check-webroot` as root. The command checks the VPN domain against the default interface, creates the dedicated directory tree under /srv/tt-acme and reads back one random challenge over TCP 80 on loopback with the VPN Host header. It removes its probe on success or error. Do not put keys, profiles or site files in this webroot. Check that Caddy can traverse the path and read challenge files. Never relax permissions on an existing private directory to make this work.

The template serves GET and HEAD for challenge tokens only. Other requests for the VPN hostname receive 404. The explicit HTTP scheme avoids enabling automatic HTTPS for the VPN hostname. A local pass cannot verify external DNS, IPv6 or provider firewall access. Production issuance, deployment and automatic renewal are separate steps. Do not run standalone Certbot or stop Caddy.
