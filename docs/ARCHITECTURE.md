# Architecture

Official endpoint v1.3.1 (commit 113cdc89559b9d2698e1477b3d0af89e95c0b7cf), verified release signature before installation. Dedicated static service UID; nftables OUTPUT filtering for IPv4/IPv6 with narrowly scoped ingress-reply exemption. No domain-filtering guarantee. Keep system resolver unchanged. ICMP tunneling initially disabled pending review; preserve host ICMPv6.

Paths: /opt/tt-server (management), /opt/trusttunnel (endpoint), /etc/tt-server (configuration), /var/lib/tt-server (last-good lists), /var/cache/tt-server (downloads), /var/backups/tt-server (backups).

Candidate feeds: ipverse country and geo, XTLS in-ru; additional ASN feed pending license review. Validate and merge CIDRs, reject empty/default routes, apply both families atomically, retain last-good snapshot. No downloaded databases in Git.

Installation order: preflight, backup, dependencies, base firewall preserving SSH, TLS, verified endpoint without autostart, configuration, isolation and validated lists, filter, service, local checks, open VPN ports, external tests, timer. Runtime fail-closed remains unresolved.
