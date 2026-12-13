# Test guide

Run commands from the repository root on Linux. Use Python 3.11 or newer. The test package uses the standard library. No production credentials or downloaded IP lists are required.

## Local checks

Run the full Python suite or select one module.

```sh
python3 -B -m unittest discover -s tests
python3 -B -m unittest tests.test_update_state
```

The suite covers feed parsing and admission, snapshots, rule rendering, transaction recovery, service identity, certificate deployment, backups and refresh diagnostics. The [snapshot fixture](snapshot_fixture.py) supplies small documentation ranges for isolated storage and firewall tests.

Run the following checks as an ordinary user. The permission test requires unprivileged user namespaces. The ordering test requires systemd-analyze.

```sh
bash tests/preflight.sh
bash tests/install_endpoint.sh
unshare -Ur bash tests/endpoint_user.sh
bash tests/nftables_ordering.sh
```

These checks use stubs or temporary units. The ordering test inspects dependencies without restarting services.

## Privileged network namespace checks

Use a disposable Linux VM with root access, Bash, Python, nftables, iproute2 and util-linux (unshare and nsenter). The packet tests require IPv6 and veth support. Run each script as root. The scripts create isolated network namespaces themselves.

```sh
bash tests/firewall_activate.sh
bash tests/firewall_guard.sh
bash tests/firewall_transaction.sh
bash tests/firewall_egress.sh
bash tests/firewall_replies.sh
```

| Script | Coverage |
| --- | --- |
| firewall_activate.sh | Initial activation, offline restoration and preservation of other tables |
| firewall_guard.sh | Live table comparison, missing or changed rules and restoration |
| firewall_transaction.sh | Dual-stack set replacement, rejection, rollback and pending-marker recovery |
| firewall_egress.sh | IPv4 and IPv6 TCP/UDP egress under different UIDs |
| firewall_replies.sh | Inbound replies, temporary isolation and recovery |

Clean installation, reboot, a live nftables service restart, production certificate renewal and real TrustTunnel QUIC traffic need separate integration checks. Consult the [review journal](../docs/REVIEW.md) for what has actually run.
