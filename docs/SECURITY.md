# Security

Development software; integrated clean installation is unverified.

IP filtering is not complete domain/service filtering. Shared hosting and CDN addresses can cause overblocking or missed destinations. UID-based filtering and conntrack reply exceptions require broader real-interface and QUIC tests. Boot checks and the reactive watchdog do not guarantee instantaneous runtime fail-closed behavior.

Preserve SSH, unrelated firewall rules and host ICMPv6. Configure a separate host/provider firewall; the installer does not implement one. Never log packet payloads or credentials.

The installer checks the official 1.3.1 archive and commit-pinned installation script against config/trusttunnel.sha256 before execution. Protect the checkout and independently review both hashes when updating pins. The installer does not verify the detached release signature.

Restrict configuration, certificate and credential permissions. Backups contain secrets, are local and unencrypted; store any exported copies securely. Automated restoration is pending.

Updates validate candidates and retain last-good state on failures where recovery succeeds. Kernel and disk changes are not jointly atomic. Certificate replacement and rollback are not crash-atomic. Actual failure recovery and scheduled production renewal require further testing.

Local doctor checks do not prove external availability or complete destination coverage.
