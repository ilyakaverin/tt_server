# ADR 0001 — Foundation

**Accepted.** The alpha implements the core design. Binary rollback and continuous runtime isolation remain open.

## Decision

Use native systemd, nftables, Bash, a POSIX shell bootstrap, GNU Make and Python's standard library on a dedicated Linux host. Keep the official TrustTunnel endpoint and its interactive wizard. Filter destination addresses for a dedicated non-root service UID. Leave the host resolver unchanged.

## Implementation in 0.1.0-alpha

- Fresh installation pins endpoint 1.3.1 and the upstream installer commit. Both downloads must match the [SHA-256 manifest](../../config/trusttunnel.sha256) before execution.
- A single nftables transaction replaces both address families. Conntrack marks distinguish replies to inbound TCP and UDP traffic. The active disk pointer and the kernel transaction have separate commit points.
- The startup gate restores and checks the filter. A periodic watchdog checks the unit, process UIDs and live table and requests shutdown on failure.
- Certbot uses standalone HTTP-01. A deploy hook and reconciliation timer handle certificate replacement independently of the optional nginx origin.

## Remaining work

Independent signature verification, retaining a previous verified binary during upgrades and automated rollback are deferred. Real QUIC behavior, restart ordering on a VM and continuous runtime isolation require further validation. See [security limitations](../SECURITY.md) and the [review journal](../REVIEW.md).
