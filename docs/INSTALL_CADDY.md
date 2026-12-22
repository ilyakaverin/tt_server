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

## Build and update Caddy L4 outside production

Use a fresh disposable Ubuntu 24.04 amd64 checkout with Go 1.26.5, Python 3, OpenSSL, GNU coreutils and Go module access. Run as an ordinary user. The build pins Caddy v2.11.4 and caddy-l4 v0.1.2 in tests/caddy_l4.py. CGO is disabled and the CPU target is amd64 v1.

```sh
bash scripts/build-caddy-l4.sh
(cd caddy-build/first && sha256sum --strict -c ../../config/caddy-l4.sha256)
```

The [workflow](../.github/workflows/build-caddy.yml) repeats the build with separate caches on the same runner. It checks the binary and dependency manifests before executing Caddy, checks the module inventory and compares both builds byte for byte. Only the listed artifact files are intended for download. Discard the workspace after use. The smoke test creates disposable private keys in the build tree.

For a downloaded caddy-l4-linux-amd64 artifact, extract into an empty directory outside the checkout. Run sha256sum --strict -c with the absolute path to [the reviewed manifest](../config/caddy-l4.sha256) from that directory before use. The archive loses executable permissions. Restore the executable bit only after verification. Never install from a failed job.

For upgrades, review upstream changes and update the Go pin in the build script and relevant workflows, and the dependency pins in tests/caddy_l4.py and the build script. On a disposable builder only, derive candidate hashes from two clean builds with the old manifest checks temporarily omitted. Review dependency and module differences, then update the four manifest lines in order (binary, go.mod, go.sum, modules.txt). Keep all checks enabled in Git. Require a clean CI rebuild, integration tests, configuration validation and a rollback rehearsal before any switch. Retain the previous binary and its matching configuration. The Telegram installer can overwrite Caddy with a stock build. Recheck its digest and modules after maintenance. No automated production update is configured.

## Render the shared listener candidate

From a disposable checkout, use two distinct lowercase ASCII DNS names. Supply the existing trusted ACME_EMAIL in the Caddy process environment at adaptation and runtime. Render again if either hostname changes. Review the relay settings against the current installation before any switch.

```sh
set -eu
candidate=$(mktemp -d)
cp templates/caddy-http01.caddy "$candidate/"
TPROXY_HOSTNAME=relay.test TT_VPN_HOSTNAME=vpn.test python3 -B -m lib.caddy_routes > "$candidate/Caddyfile"
printf '%s\n' "$candidate"
```

Keep the imported file beside the rendered Caddyfile. The [template](../templates/Caddyfile.l4.in) disables automatic redirects and explicitly redirects relay HTTP to standard HTTPS to avoid advertising port 8444. The VPN HTTP site serves only challenge tokens. TCP 443 accepts two SNI names and closes unmatched connections. Keep both internal TLS listeners on IPv4 loopback and retain the relay backend at 127.0.0.1:8080. There is no UDP listener in this template.

Only the relay hop sends PROXY v2. The loopback HTTPS listener requires a PROXY header before TLS so Caddy can forward the client IP to the relay. Any local process able to connect to 8444 could assert a false source address. Review local access and verify the address seen by the relay before deployment. Never trust this address for authentication. The VPN hop passes TLS unchanged and sees a loopback peer. Rendering does not change any service.
