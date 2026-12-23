# Agent instructions

Target Ubuntu 24.04 LTS, Ubuntu 26.04 LTS and Debian 13, x86_64. Use official pinned TrustTunnel binaries, Bash, POSIX bootstrap, GNU Make, nftables and Python stdlib only. No Docker, web UI, databases or telemetry. Work incrementally; never deploy or modify a VPS without explicit approval. Never commit secrets, live configuration or downloaded IP lists. Preserve SSH and unrelated firewall rules. Treat filtering as unproven until dual-stack TCP/UDP, ingress replies, QUIC, reboot, rollback and runtime fail-closed behavior are validated. Document decisions and limitations; do not claim tests were run when they were not.

## Current priority — Caddy L4 integration

Before each session and each logical step, read [the integration plan](docs/CADDY_L4_PLAN.md) and [the progress log](docs/PROGRESS.md). Identify the next unfinished item and check the intended action against both documents. Preserve Telegram proxy operation. The plan does not authorize VPS changes.

After every logical step, verify the result and immediately update the Russian progress log and its current summary. Record date, task ID, work, files, checks and outcomes, failures, blockers, decisions and next action. Mark a plan item complete only after its criteria pass. Reconcile both documents before continuing or handing off. Never include secrets or live configuration. Keep technical test evidence in docs/REVIEW.md as well.
