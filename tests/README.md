# Test guide

Run commands from the repository root on Linux. Use Python 3.11 or newer. The test package uses the standard library. No production credentials or downloaded IP lists are required.

## Local checks

Run the full Python suite or select one module.

```sh
python3 -B -m unittest discover -s tests
python3 -B -m unittest tests.test_update_state
```

The suite covers feed parsing and admission, snapshots, rule rendering, transaction recovery, service identity, watchdog restart races with stubbed systemd properties, certificate deployment, backups and refresh diagnostics. The [snapshot fixture](snapshot_fixture.py) supplies small documentation ranges for isolated storage and firewall tests.

Run the following checks as an ordinary user. The permissions and runtime lock tests require unprivileged user namespaces. The ordering test requires systemd-analyze.

```sh
bash tests/preflight.sh
bash tests/install_endpoint.sh
bash tests/install_flow.sh
unshare -Ur bash tests/endpoint_user.sh
unshare -Ur bash tests/runtime_locks.sh
bash tests/nftables_ordering.sh
```

These checks use stubs or temporary units. The ordering test verifies all five project services and three timers with systemd-analyze, substitutes a harmless endpoint executable and a fixture nftables unit, and inspects dependencies without restarting services.

The install flow test requires unprivileged user, mount and network namespaces. It runs the checkout’s Makefile and scripts/install.sh against temporary filesystems, with simulated package management, network checks, binary installation, feeds, firewall, Certbot, systemd and doctor. It checks startup order, retries, refusal to overwrite an installation and cleanup requests on failure. It cannot establish that the real services start or stop on any target OS.

ShellCheck is an optional development check. Installation and runtime do not require it.

```sh
shellcheck -x bootstrap.sh scripts/*.sh tests/*.sh
```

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

## Observing nftables restart ordering (#7)

Use only a disposable VM with console access and an independent recovery path. A flushing configuration can remove SSH protection and unrelated firewall rules. Start with a healthy installation, both services active and a known test configuration that flushes the ruleset on restart. Pause unrelated maintenance. The observer never initiates a restart.

1. As root in /opt/tt-server run `python3 -B tests/nftables_restart.py`. Wait for the prompt after the first successful doctor check.
2. In a separate VM console run `systemctl restart nftables.service` once. Wait for endpoint recovery without manually starting it. Do not use reload.
3. Press Enter in the observer. Record the OS, systemd version and result without host identifiers in docs/REVIEW.md.

The observer checks the loaded dependencies and startup gate, both invocation IDs, the tt_filter table handle and stable health checks. It requires strictly ordered monotonic timestamps showing endpoint shutdown completed before nftables began stopping and endpoint activation began after nftables became active. Missing or tied timestamps are inconclusive. The handle change confirms replacement, but cannot identify which operation removed the old table. This is evidence of service ordering for one restart. It does not continuously trace packets or cover reload, direct ruleset edits or concurrent maintenance.

## HTTP/3 idle response experiment (#16)

Use the [pinned Linux x86_64 archive](https://github.com/TrustTunnel/TrustTunnel/releases/download/v1.3.1/trusttunnel-v1.3.1-linux-x86_64.tar.gz) outside the checkout. The script verifies its SHA-256, creates temporary credentials and a local certificate, and launches the binary on port 18443 with a delayed loopback origin on 18444. Requires OpenSSL, GNU tar and curl with HTTP3 support. Check `curl -V` first.

As an ordinary user, run the control with the archive path as the first argument.

```sh
bash tests/quic_idle.sh /tmp/trusttunnel-v1.3.1-linux-x86_64.tar.gz control
```

The control requires successful HTTP/3 responses for immediate and eight-second delayed requests. A UDP relay measures both directions with the same monotonic clock as the origin. It records packet times in memory without logging payloads. The request must be silent for more than four seconds immediately before the origin responds. The control leaves kernel timeouts unchanged and cannot verify expiry. On a disposable target VM only, run the following separately as root with the namespace prerequisites above and setpriv.

```sh
bash tests/quic_idle.sh /tmp/trusttunnel-v1.3.1-linux-x86_64.tar.gz kernel
```

The reproducer uses isolated client and endpoint network namespaces. The client uses a blocked documentation address. Only the endpoint namespace changes both UDP conntrack timeouts. First the delayed request must succeed with 30-second tracking and no additional IPv4 drops. With four-second tracking, a new source port avoids reusing the baseline flow. Reproduction requires measured silence, a delayed origin response, curl timeout, a higher IPv4 drop count and a working fresh request. Inspect any failure before drawing conclusions. A client sending keepalives faster than four seconds may preserve tracking. This tests the HTTP/3 reverse proxy path, not authenticated VPN traffic or connection migration.

## Installed service isolation and descriptor limits (#20)

Use a disposable target VM after installing the current checkout and starting the service with that unit. From /opt/tt-server as root, run the first command at idle and the second during representative client traffic. The second command also downloads the configured external feeds once through the normal transient worker after sampling.

```sh
python3 -B -m tests.runtime_hardening
python3 -B -m tests.runtime_hardening --seconds 60 --feeds
```

The check compares the installed unit with the checkout, runs doctor, checks for a separate mount namespace and reads NoNewPrivs, seccomp mode and capability masks from the main process. It rejects a changed invocation or changed limits. The per-second descriptor counts can miss short spikes. Record the observed range and soft and hard limits with the OS version, load and client protocols. The test generates no client load and sets no pass threshold for capacity.

The optional feed check creates a private candidate under /var/cache/tt-server and removes it without staging, switching snapshots or applying rules. A worker failure fails the check. These observations cannot prove every sandbox directive is enforced. Verify successful startup and real TCP and UDP client traffic separately.

### Optional isolated Caddy L4 check (1.1)

On a disposable Linux runner outside production with Go 1.26.5, Python 3.11+, OpenSSL 3 and module download access, run `python3 -B tests/caddy_l4.py`. It builds a temporary Caddy with L4 and uses ephemeral loopback ports and synthetic TLS certificates. No root privileges required. Tests SNI routing and ALPN only, with no TrustTunnel or Telegram traffic.

In CI, TT_TEST_ENDPOINT points at the verified temporary 1.3.1 executable. This also runs tests/l4_endpoint.py using a temporary Go standard library HTTP/2 probe, random credentials and Linux loopback sockets. It checks CONNECT _check authentication and the endpoint TCP peer while TLS is open. No external destination is contacted by the probe.

The coexistence workflow checks the pinned Linux CLI archive digest and runs the upstream relay carrier suite against an echo backend. A temporary Go overlay points the relay fixture through the shared L4 listener. The client uses SOCKS mode with a temporary certificate and credentials.

The Ubuntu 24.04 prerequisites workflow runs bootstrap only on a disposable GitHub runner. Where AppArmor restricts unprivileged user namespaces, the workflow grants userns to its temporary copy of unshare only and removes the profile on exit. This is a test prerequisite, not part of server installation.

The twelve Caddy install-flow cases use stubbed socket and systemd output. They cover staging, ownership conflicts, missing listeners, inactive service, a missing main PID, port and unit races during package installation, existing state and socket inspection failure. The twelve standalone cases cover TCP and UDP conflicts, invalid credentials, download failure, one Certbot invocation on success, failed deployment and service lifecycle errors.

The hosted runner also runs `tests/standalone_start.sh` after the Caddy account test. It starts the official binary in a private network namespace with a generated standalone profile and a temporary certificate trusted only by the fixture. The test checks initial deployment, TCP and UDP sockets and HTTP/2 negotiation without contacting a public CA.

The Ubuntu job also installs the pinned binary on its disposable runner and checks that the dedicated account can read but cannot edit the staged profile. The L4 job uses the same profile generator, then supplies temporary test certificates. Neither step deploys the systemd unit or tests the production firewall.

In disposable namespaces, run firewall_egress.sh and firewall_guard.sh with argument 8443 for the Caddy layout or 443 for standalone. Each egress run covers three UIDs, two IP families, TCP and UDP and two destination classes. firewall_caddy.sh adds a synthetic loopback block to exercise the TCP reply exception and UDP denial, then compares a separate table before and after the test.

The L4 job checks the real local listener and TLS probe on the isolated frontend port using the temporary CA. Unit tests cover PID mismatches, wildcard binds, unexpected UDP, certificate and ALPN mismatch, broken routing and watchdog restart handling. A live systemd deployment and off-host reachability require separate testing.

## HTTP-01 integration

The isolated ACME workflow downloads Pebble v2.10.3 as a test-only CA, builds the L4-enabled Caddy and installs Certbot on an ephemeral runner. The issuance step runs with only loopback in a private network namespace and temporary mounts for hostname resolution, the webroot and Certbot state. The relay uses Caddy internal TLS. The test verifies a VPN challenge and certificate, rejects non-challenge paths, checks cleanup and compares the relay certificate and Caddy PID before and after issuance. It does not contact a public CA.

For certificate publication the ACME fixture performs two explicit issuances against Pebble, verifies the real service group's access and the denial of access to the Certbot key, Caddy state and backups, and checks mismatch rejection. A simulated readiness failure exercises directory rollback with real files. The service manager calls are mocked. This does not exercise scheduled renewal.

The renewal phase forces Certbot renewal against Pebble, invokes the deploy hook with a simulated inactive endpoint and compares both deployed files with the renewed lineage. Caddy automatically rotates a short-lived internal certificate. The pinned tproxy-server test package uses a local echo backend. The client verifies fresh HTTPS connections and echoes on a single WebSocket until both renewals are observed. This does not cover live Telegram traffic or production SNI routing.

## Shared gateway in the L4 job

The workflow passes the synthetic keys, Caddy and HTTP/2 probe from the earlier smoke test to gateway.sh in a private runner directory. Run only on a disposable runner. The script starts three network namespaces with no Internet route. Only the server namespace has a route to the origin alias 192.0.0.9, assigned to the observer's loopback. The endpoint rejects documentation destinations with its default private-network policy. Keep that policy enabled. Never run the origin or client probes against an external network.

The official SOCKS client sends TCP, UDP echo and a DNS query to the observer through the rendered L4 gateway. The observer checks the source IP of each flow. The pinned relay fixture verifies a single WebSocket across the checks using a local echo backend. The test checks the server-side client-facing IPv4 address for closed TCP ports 8080, 8443 and 8444. This covers neither public reachability nor system-wide DNS routing.

## Firewall loss with a running relay

The L4 workflow runs gateway_watch.sh only on a fresh GitHub-hosted Ubuntu VM after gateway.sh. It creates a dedicated user, installs temporary copies of project units and places the endpoint and watchdog in a named network namespace. The privileged startup gate explicitly enters the same namespace. The VM is discarded afterwards. Never run this script on a working server.

The test waits for a successful timer check, deletes only the isolated tt_filter table, and requires a failed watchdog, a successful stop job, an inactive endpoint and no listener on 8443. The relay fixture must keep its WebSocket and return another echo. The elapsed time is one sample. See the [security notes](../docs/SECURITY.md#detection-window-after-filter-loss).

## Offline lifecycle guest

The reproducible build workflow uses lifecycle_vm.sh on a disposable GitHub runner. It creates a fresh Ubuntu 24.04 disk and boots QEMU without a NIC or shared host mount. The guest-only lifecycle_guest.sh installs the fixture services inside that disk, replaces test certificates, samples idle usage, restarts services, reboots the guest and restores stock HTTPS. Never run this guest script directly on a host. The [review journal](../docs/REVIEW.md) separates guest checks from the network and ACME tests.

## Offline systemd acceptance (#7, #20, #28)

The acceptance job in [build-caddy.yml](../.github/workflows/build-caddy.yml) runs `tests/lifecycle_vm.sh acceptance` on a GitHub-hosted Ubuntu runner. The guest has no shared host filesystem or network adapter. It uses a dummy interface, documentation prefixes, a private certificate and the pinned standalone endpoint. Never execute the guest script on a real server. It deliberately flushes the guest firewall and removes the managed table.

The guest checks the installed unit and process during a single TLS session, samples the endpoint and firewall around a systemd restart, then checks stop propagation and explicit recovery. It also restarts the endpoint while the watchdog timer is enabled, removes the table and requires the failure handler to stop the endpoint before recovery. This checks systemd ordering and observed states. It cannot exclude every possible timing race or establish behavior under load.

The separate feeds job exercises the real DynamicUser worker on a disposable online runner. It validates a temporary candidate without applying a firewall update.
