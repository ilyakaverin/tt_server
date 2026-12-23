# ADR 0002 — Share TCP 443 with the Telegram relay

**Accepted for the integration branch, 2026-12-21.** The installer currently stops at [staging](../INSTALL_CADDY.md). [ADR 0001](0001-foundation.md) still describes standalone installation.

## Context

An existing Caddy installation serves a Telegram relay. The VPN needs a second hostname on the same public IPv4 address and TCP port. The standalone wizard, HTTP-01 standalone challenge and public endpoint listener compete for ports already owned by Caddy. Keeping TLS termination at TrustTunnel also preserves its own HTTP/2 authentication.

## Decision

Use the [Caddy L4 module](https://github.com/mholt/caddy-l4) to select a TCP backend from the TLS ClientHello SNI. Reject missing and unknown names. Use one Caddy deployment. Do not add a separate proxy daemon or enable UDP 443 for the VPN.

| Entry | Planned destination | TLS owner |
| --- | --- | --- |
| TCP 443, relay SNI | Local Caddy HTTPS on 127.0.0.1:8444, then the existing relay | Caddy |
| TCP 443, VPN SNI | TrustTunnel on 127.0.0.1:8443 with HTTP/2 only | TrustTunnel |
| TCP 80, VPN ACME challenge | Dedicated HTTP-01 webroot served by Caddy, pending phase 3 | Plain HTTP |

Keep Caddy responsible for the relay certificate. Plan separate Certbot webroot issuance for the VPN. The VPN account must never need access to Caddy's certificate store. The existing relay backend and its firewall remain separate from the VPN service UID.

## Consequences

- Both services depend on the front listener. Keep an independent console, a second SSH session, the current binary and configuration, and a tested timed rollback before any cutover.
- Both proxied backends can see the local peer. Review per-IP limits before deployment. SNI selects a destination and provides no client authentication. The VPN requires a nonempty client list even on loopback.
- Reserve 8443 for the local filter layout. Only tracked TCP replies to loopback get the exception described in [architecture](../ARCHITECTURE.md#local-caddy-filter). Keep the endpoint-only watchdog stop action.
- A stock Caddy replacement, including a relay reinstall, can remove L4. Verify modules and configuration before switching binaries. Keep builds off the production VPS.

## Evidence and limits

The [review journal](../REVIEW.md) records Caddy 2.11.4 with L4 v0.1.2, endpoint 1.3.1 and Linux CLI 1.3.0. The relay suite used an echo backend, temporary ports and separate test processes. The firewall tests used network namespaces. These results do not validate the final single-process Caddy configuration, real Telegram, mobile clients, public reachability, certificate renewal or rollback. Track these in the [integration plan](../CADDY_L4_PLAN.md).
