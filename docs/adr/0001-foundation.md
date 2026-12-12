# ADR 0001 — Foundation

Status: accepted design, implementation pending.

Use native systemd, nftables, Bash, GNU Make and Python standard library. No fork of TrustTunnel initially. No DNS filter initially. Use Certbot standalone on dedicated VPS. Pin endpoint version; keep previous verified binary for rollback. Use a separate service UID and atomic dual-stack list transactions. Exact ingress-reply exemption and runtime fail-closed mechanism remain open.
