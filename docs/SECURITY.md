# Security

Development software; integrated clean installation is unverified.

IP filtering is not complete domain/service filtering. Shared hosting and CDN addresses can cause overblocking or missed destinations. UID-based filtering and conntrack reply exceptions require broader real-interface and QUIC tests. The watchdog discards a failed identity or table check if systemd reports a different invocation or a non-active unit. Unreadable state fails closed. A restart can still occur between the final state read and the stop job. Boot checks and the reactive watchdog do not guarantee instantaneous runtime fail-closed behavior.

Preserve SSH, unrelated firewall rules and host ICMPv6. Configure a separate host/provider firewall; the installer does not implement one. Never log packet payloads or credentials.

The installer checks the official 1.3.1 archive and commit-pinned installation script against config/trusttunnel.sha256 before execution. Protect the checkout and independently review both hashes when updating pins. The installer does not verify the detached release signature.

Restrict configuration, certificate and credential permissions. Backups contain secrets, are local and unencrypted; store any exported copies securely. Automated restoration is pending.

Updates validate candidates and retain last-good state on failures where recovery succeeds. Kernel and disk changes are not jointly atomic. Standalone certificate deployment replaces two files separately. The Caddy mode exchanges a complete directory, but filesystem publication and service restart remain separate operations. Actual failure recovery and scheduled production renewal require further testing.

Local doctor checks do not prove external availability or complete destination coverage.

## Destination list admission

Both text CIDRs and XTLS records are checked as a collapsed union at candidate creation and again before initial or update staging. Every input address remains in this union, including any reserved island inside a larger prefix. The policy rejects non-global, multicast and special-purpose overlaps, limits IPv6 to 2000::/3 and protects configured firewall addresses plus addresses reported by ip on all current interfaces at staging time. An address lookup failure aborts staging. Review exclusions against the IANA [IPv4](https://www.iana.org/assignments/iana-ipv4-special-registry/) and [IPv6](https://www.iana.org/assignments/iana-ipv6-special-registry/) registries when changing this policy.

| Family | Shortest prefix | Merged prefix count | Total coverage |
| --- | --- | --- | --- |
| IPv4 | /12 | 2,000–50,000 | 2^24–2^27 addresses |
| IPv6 | /28 | 2,000–50,000 | 2,048–65,536 equivalents of /32 |

These project limits allow headroom above the observed feeds and reject unusually small or broad snapshots. They are operational estimates. Recheck them when source composition changes. The relative change checks still apply to updates. A rejection leaves the last-good snapshot intact. This policy does not retroactively revoke stored snapshots or track interface changes between updates.

## UDP tracking and idle clients

In standalone mode the input chain sets a conntrack mark on packets arriving at the configured address and port. The output chain accepts a service UID reply only when conntrack identifies the reply direction and that mark is present. Avoid host firewall `notrack` rules on either direction of TCP or UDP 443 and avoid collisions with mark bit 0x40000000. The project guard verifies its own table only.

After UDP state expires, the first server datagram can create a new unmarked flow. If the client address belongs to a blocked prefix, the normal egress rule drops that datagram. A new client connection can restore connectivity. Read the host's nf_conntrack_udp_timeout and nf_conntrack_udp_timeout_stream under /proc/sys/net/netfilter. Measure time between actual packets, since keepalives can refresh the entry even while an application request is waiting.

The [HTTP/3 experiment](../tests/README.md#http3-idle-response-experiment-16) reproduced the loss on Debian's 6.12.117 cloud kernel with TrustTunnel 1.3.1. With an IPv4 client in the blocked set and eight seconds of measured silence, the response arrived with both UDP tracking timeouts at 30 seconds. At four seconds the client timed out, the IPv4 drop counter increased and a new request succeeded. These are accelerated test settings inside a network namespace. The experiment covers the reverse proxy path and does not establish how often authenticated VPN clients encounter this condition at host defaults.

The pinned endpoint sets QUIC max idle timeout from client_listener_timeout_secs (default 600 seconds). Actual traffic also depends on the peer. Neither the listener timeout nor a long HTTP request establishes how long a flow was silent. A blanket source-port exception could also permit unrelated outbound UDP. Keep the marked-reply requirement until a narrower alternative has passed both positive reply and negative egress tests.

## Forwarding assumptions

The UID filter must see the final destination. An upstream SOCKS5 proxy can move the destination connection to another process, so installation and doctor reject it. Private network access for tunneled clients must remain disabled. The operator-configured reverse proxy origin is separate. Recheck defaults against the [pinned settings implementation](https://github.com/TrustTunnel/TrustTunnel/blob/113cdc89559b9d2698e1477b3d0af89e95c0b7cf/lib/src/settings.rs) when changing the endpoint pin.

In standalone mode an address change can prevent ingress marking for new local addresses and break replies to clients in blocked ranges. The periodic watchdog compares the live table with the saved configuration. Doctor checks the current default interface and forwarding options. The Caddy watchdog also validates the local forwarding and authentication settings on disk. These checks do not prove which configuration a running process loaded.

## Runtime isolation

The endpoint unit limits device access, kernel settings, modules, kernel logs, cgroups, namespace creation, personality changes and syscall architectures. It permits UNIX, IPv4, IPv6 and netlink sockets. The privileged startup command still needs nftables and a temporary network namespace to check the reference rules. Verify that gate and TCP/UDP operation together on each target system. Offline systemd scores measure configuration exposure and cannot prove runtime behavior.

Root list jobs use a transient systemd service with DynamicUser, private temporary storage and read-only system files. The worker downloads and parses feeds, then passes two normalized lists through a bounded pipe. The caller validates both families before staging and checks protected addresses at staging time. Worker failure aborts the refresh without switching to root downloads. Non-root test invocations use the caller's own identity.

The shared lock helper checks /run/tt-server (root, 0700) and its individual locks (root, 0600). It rejects symlinks, non-regular lock files and multiple hard links. Certificate deployment and backup share cert.lock. A different Certbot lineage produces a warning without logging the path. Review the certificate names locally with `certbot certificates` if a renewal was skipped.

## Local HTTP/2 endpoint

The upstream endpoint can accept a loopback listener without credentials. Caddy exposes that listener to external users. Staging requires a client. Keep certificate verification enabled on clients. Protect credentials.toml as plaintext and restrict membership of the service group. The service startup gate validates the managed port 8443, loopback listener, HTTP/2 only, fixed credentials file, nonempty client list and forwarding policy before filter activation. The standalone port 443 requires the original wildcard IPv4 listener. Configuration is root-managed. Concurrent administrative edits between checks and startup remain possible. Stop the service before editing. A direct invocation of the binary bypasses the systemd gate.

Caddy mode reserves port 8443 for the local endpoint. Keep loopback connection tracking enabled. The reply exception matches the local TCP flow, not the identity of the connecting process. Any local process can attempt authentication. Outbound destination filtering applies only to sockets owned by the dedicated UID. A missing filter can allow traffic until the watchdog detects it and the stop job runs.

## Caddy-mode certificate boundary

Use a dedicated Certbot lineage for the configured VPN hostname. Keep Certbot archives, Caddy storage and private backups inaccessible to the service account. Only the deployed VPN pair belongs in /opt/trusttunnel/certs. Both regular files must be owned by root:trusttunnel with mode 0640, the directory 0750. Restrict group membership and audit inherited ACLs separately. Never grant the endpoint access to other TLS keys.

The deploy hook expects standard numbered fullchain and privkey files under the matching Certbot archive. It validates the hostname, server chain, key correspondence and at least seven days of remaining certificate validity. Doctor warns earlier at 21 days. Keep privileged edits and service management serialized with deployment. The certificate lock coordinates project jobs but cannot prevent an independent administrator changing state.

### Detection window after filter loss

The watchdog checks periodically. If the table disappears just after a successful check, the endpoint can still forward traffic without the intended restrictions until systemd stops it. The [isolated timer test](https://github.com/ilyakaverin/tt_server/actions/runs/51192914909/job/158116303058) observed 30 seconds from deletion to inactivity. Scheduling, verification and stop latency can extend that window. This measurement is no upper bound. The test did not measure packets during the gap. A deployment requiring uninterrupted enforcement needs additional protection before cutover.
