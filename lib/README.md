# Python modules

The Makefile and systemd units invoke modules with `python3 -m lib.<module>` from the repository root. They use the Python standard library and system tools.

| Area | Modules |
| --- | --- |
| Installation and endpoint checks | install_network, caddy_endpoint, endpoint_config, endpoint_identity, endpoint_health, caddy_health |
| Text and binary feeds, admission policy | fetch_lists, networks, geoip, feed_policy |
| Snapshot storage, validation and active pointer | snapshots, active_snapshot |
| nftables generation | nft_render, nft_filter, nft_update |
| Activation, transactions and live comparison | nft_activate, nft_transaction, nft_guard |
| Startup, watchdog, refresh and diagnostics | firewall_ready, firewall_watch, firewall_update, update_state, firewall_stats, doctor |
| Certificates, backups and retention | acme_webroot, cert_deploy, cert_pair, backup, retention, runtime_lock |

[nft_emergency.py](nft_emergency.py) renders a separate UID isolation table for [reply and recovery tests](../tests/firewall_replies.sh) and [unit tests](../tests/test_nft_emergency.py). [firewall_watch.py](firewall_watch.py) rechecks the active invocation after identity or table errors to avoid stopping a replacement instance. Production watchdog failures trigger [tt-firewall-stop.service](../systemd/tt-firewall-stop.service). No production unit installs the experimental table.

See [architecture](../docs/ARCHITECTURE.md) for storage, locking and lifecycle details.
