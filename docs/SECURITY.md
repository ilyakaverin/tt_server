# Security

Development software; integrated clean installation is unverified.

IP filtering is not complete domain/service filtering. Shared hosting and CDN addresses can cause overblocking or missed destinations. UID-based filtering and conntrack reply exceptions require broader real-interface and QUIC tests. Boot checks and the reactive watchdog do not guarantee instantaneous runtime fail-closed behavior.

Preserve SSH, unrelated firewall rules and host ICMPv6. Configure a separate host/provider firewall; the installer does not implement one. Never log packet payloads or credentials.

The installer checks the official 1.3.1 archive and commit-pinned installation script against config/trusttunnel.sha256 before execution. Protect the checkout and independently review both hashes when updating pins. The installer does not verify the detached release signature.

Restrict configuration, certificate and credential permissions. Backups contain secrets, are local and unencrypted; store any exported copies securely. Automated restoration is pending.

Updates validate candidates and retain last-good state on failures where recovery succeeds. Kernel and disk changes are not jointly atomic. Certificate replacement and rollback are not crash-atomic. Actual failure recovery and scheduled production renewal require further testing.

Local doctor checks do not prove external availability or complete destination coverage.

## Destination list admission

Both text CIDRs and XTLS records are checked as a collapsed union at candidate creation and again before initial or update staging. Every input address remains in this union, including any reserved island inside a larger prefix. The policy rejects non-global, multicast and special-purpose overlaps, limits IPv6 to 2000::/3 and protects configured firewall addresses plus addresses reported by ip on all current interfaces at staging time. An address lookup failure aborts staging. Review exclusions against the IANA [IPv4](https://www.iana.org/assignments/iana-ipv4-special-registry/) and [IPv6](https://www.iana.org/assignments/iana-ipv6-special-registry/) registries when changing this policy.

| Family | Shortest prefix | Merged prefix count | Total coverage |
| --- | --- | --- | --- |
| IPv4 | /12 | 2,000–50,000 | 2^24–2^27 addresses |
| IPv6 | /28 | 2,000–50,000 | 2,048–65,536 equivalents of /32 |

These project limits allow headroom above the observed feeds and reject unusually small or broad snapshots. They are operational estimates. Recheck them when source composition changes. The relative change checks still apply to updates. A rejection leaves the last-good snapshot intact. This policy does not retroactively revoke stored snapshots or track interface changes between updates.
