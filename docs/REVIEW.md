# Development review

Public summary; live infrastructure identifiers and private logs omitted.

## Verified on Ubuntu 26.04 x86_64
- Bootstrap scaffold exists; installation not yet tested.
- Three upstream sources downloaded and normalized: 13,889 IPv4 and 10,016 IPv6 prefixes in tested snapshot.
- Snapshot integrity, idempotency and corruption rejection passed.
- nftables set and UID/conntrack filter generators passed syntax checks in isolated namespaces.
- Atomic set replacement passed; invalid transaction rejected. Stronger rollback test with changed payload remains pending.
- At c7a4cf6: 11 unit tests passed.

## Current stage 3.4.4.2
Transaction coordinator uses shared store lock, verified snapshots, durable pending marker, atomic kernel set replacement and committed active pointer. Recovery reapplies active snapshot. New tests pending.

## Open issues
Initial activation and boot restoration of chains, trusted directory ownership, runtime fail-closed, mark collision, UDP expiry, QUIC migration, UID-less packets, dual-stack functional tests, and service integration remain unresolved. IP coverage is incomplete; shared infrastructure may be overblocked. No production deployment yet.

## Stage 3.4.4.2 verification
At ae8f203 all 12 unit tests passed on Ubuntu 26.04 (0.012 s). Transaction tests use an injected mock apply function; real kernel/disk recovery is not yet verified. Runtime fail-closed remains open.

## Stage 3.4.4.3 — emergency isolation
Added a pure renderer for a separate inet tt_emergency output chain at priority -150, dropping packets attributed to the dedicated service UID. Root UID rejected. No application or removal orchestration yet. This is not independent fail-closed: a global ruleset deletion removes both tables, and packets without socket UID may escape. Startup guard, runtime detection, independent containment and functional tests remain pending.

## Stage 3.4.4.3 verification
At d0de96c, 13 unit tests passed (0.011 s). Emergency table syntax, creation and removal passed in an isolated network namespace. Priority -150 rendered as mangle. Actual packet isolation, startup guard, automatic runtime detection and independent fail-closed remain unverified or unimplemented. Next: functional firewall tests in isolated namespaces.

## Stage 3.4.5.1
Added tests/firewall_egress.sh (404810f): disposable network namespaces, veth pair, documentation addresses, TCP/UDP echo probes, root control and dedicated test UID. Sixteen expected outcomes. Execution pending. Requires root, iproute2, nftables, Python and unshare/nsenter. Does not verify QUIC or inbound reply exceptions.

### First egress test attempt
Three root IPv4 probes passed; root UDP to the secondary address failed. Likely wildcard UDP reply source mismatch, not established by packet capture. Commit 17acdb4 binds separate echo sockets to each destination. Firewall code unchanged; rerun pending.

### Stage 3.4.5.1 verification
At c663632 all 16 functional probes passed across isolated veth namespaces. Root controls and ordinary destinations passed for both families and TCP/UDP; unwanted destinations were blocked for test UID 65534. Drop counters: IPv4 2 packets/92 bytes, IPv6 2 packets/132 bytes. Reply exception counter remained zero, as expected for this test. Inbound reply exceptions, emergency isolation, QUIC and runtime fail-closed remain unverified. No host firewall changes.

## Stage 3.4.5.2
Added tests/firewall_replies.sh (fa6620e): isolated dual-stack TCP/UDP service under test UID, probes from unwanted addresses before, during and after emergency isolation. Twelve expected outcomes. Execution pending. Outbound initiation was tested separately in 3.4.5.1. Actual QUIC, UID-less packets and independent fail-closed remain open.

### First reply test attempt
Service failed to bind privileged port 443 after dropping privileges (PermissionError). Commit 43d86a4 changes the test listener, client and generated ingress rule to port 18443. No production firewall changes; rerun pending.

### Second reply test attempt
All four baseline reply probes passed. Emergency table recorded 3 drops/150 bytes, but the echo server terminated on UDP send PermissionError (EPERM), invalidating subsequent denial probes and recovery. Commit 01ccae6 handles send errors and checks server liveness before removing emergency rules. Full verification pending; production rules unchanged.

### Stage 3.4.5.2 verification
At b355862 all 12 reply/emergency/recovery probes passed over isolated veth namespaces for IPv4/IPv6 and TCP/UDP. Emergency drops: 6 packets/360 bytes; marked reply accepts: 16 packets/944 bytes. Server liveness check passed and connectivity recovered after emergency table removal. Combined with 3.4.5.1, 28 functional scenarios passed. Actual TrustTunnel/QUIC, UID-less packets, automatic runtime detection and independent fail-closed remain unverified. Next: kernel transaction and recovery integration tests. No host firewall changes.

## Stage 3.4.5.3
Added tests/firewall_transaction.sh (bec2c80): real nftables in disposable network namespace, dual-stack snapshot update, invalid changed-payload transaction, coordinator rollback, simulated pending-marker recovery and chain preservation. Execution pending. Does not simulate power loss or verify boot restoration or continuous packet filtering during update.

### Stage 3.4.5.3 verification
At bbcbdb2 all five kernel transaction checks passed: dual-stack update, atomic rejection of changed payload with nonexistent set, coordinator rollback, pending-marker recovery and chain preservation. Expected nftables error observed. Cumulative previously verified results: 13 unit tests, 16 egress probes, 12 reply/emergency probes and 5 transaction checks. No host firewall changes. Boot restoration, independent runtime fail-closed, power-loss durability and actual TrustTunnel/QUIC integration remain open.

## Stage 3.4.6.1
Added offline activation/restoration under shared store lock (1498163), using nft destroy and recreate of owned table in one transaction. Endpoint must be stopped by caller; this is not enforced yet. Initial pointer committed after kernel success; restoration uses verified active pointer and clears pending only after success. Emergency and unrelated tables untouched. Integration test 29a18a9 pending. Trusted directory ownership, startup orchestration and independent runtime fail-closed remain open.

### Stage 3.4.6.1 verification
At e7e255d all five activation checks passed in an isolated network namespace: initial activation, offline restoration, replacement, corruption rejection and preservation of unrelated/emergency tables. Cumulative previously verified checks: 51. Actual reboot, endpoint stop enforcement, startup orchestration and independent runtime fail-closed remain open. No host firewall changes.

## Stage 3.4.6.2
Added nft_guard.py (6b1ba6b): under shared snapshot lock, compare live owned table JSON against independently rendered nftables reference in a temporary network namespace, ignoring handles and counters. Test 4b79f1b checks valid, empty set, missing rules/table and restoration. Execution pending. Requires root namespace privileges; reference rebuild overhead and JSON ordering may cause conservative failures. Does not inspect other tables or guarantee continuous protection; service stop, emergency orchestration and independent fail-closed remain open for systemd integration. No production changes.

### Stage 3.4.6.2 verification
At cdb0361 all five guard checks passed: valid firewall, empty set rejection, missing rules rejection, missing table rejection and restored firewall. Expected missing-table error observed. Cumulative previously verified checks: 56. Core firewall development milestone complete; startup orchestration, automatic emergency stop, independent fail-closed and actual endpoint integration remain open. No host firewall changes. Next: pinned endpoint installation and signature verification.

## Stage 3.5 — revised installation approach
User chose upstream README installation and interactive setup wizard instead of custom downloader/config generator. Initial version argument with leading v caused a doubled prefix and HTTP 404. Subsequent wizard output confirms endpoint installed, configuration generated and production ACME HTTP-01 certificate issued. Exact installed version not yet verified; independent GPG verification omitted by user choice. No endpoint service startup confirmed. Certificate renewal, dedicated service identity, firewall activation and systemd integration remain open. No private deployment identifiers recorded.

### Installation target
Added make install-trusttunnel: preflight, refuse existing endpoint/configuration, official upstream latest-release installer with pipeline failure checking, then interactive upstream setup wizard. No service activation. Requires existing bootstrap tools. Dry-run and existing-install refusal verification pending; fresh installation via Make not yet tested. Full make install orchestration deferred.

## Stage 3.6.1–3.6.2
Confirmed installed endpoint 1.3.1 and inactive service. Upstream service template runs as root by default. Created dedicated non-login system identity and restricted configuration/certificate permissions to root ownership and service-group read access. All six manual read/non-write checks and unprivileged version invocation passed. Added scripts/endpoint-user.sh to automate the procedure; script itself not yet tested. UID must be resolved dynamically. Service capabilities, runtime configuration compatibility and firewall startup ordering remain pending.

## Stage 3.6.3
Added draft systemd/trusttunnel.service based on upstream template, dedicated identity, bind-service capability, read-only system protection and privileged startup gate. The referenced firewall-ready.sh is intentionally not yet implemented; service must not be installed or started until gate and boot restoration are wired. Unit syntax and endpoint runtime compatibility pending. Startup gate is not continuous fail-closed protection.

## Stage 3.6.4 — storage preparation
Added scripts/prepare-storage.sh for root-owned mode 0700 persistent configuration, list store, cache and backup directories. Next deploy a root-owned checkout, stage the initial snapshot and verify storage. No firewall activation or service startup in this step. Startup gate still pending; persistent store must be writable by privileged preparation outside read-only endpoint sandbox.

### Stage 3.6.4 verification
Persistent checkout and storage preparation succeeded. Fresh source download and initial snapshot staging succeeded: 13,889 IPv4 and 10,016 IPv6 prefixes, 23,905 total, 412 KiB store. Snapshot identifier matches prior integration run. Observed root ownership and mode 0700 on private directories, mode 0600 lock, root-owned checkout mode 0755. Active pointer not yet published; firewall and endpoint not activated. Next: persistent filter parameters and startup restoration/check gate.

## Stage 3.6.5
Added firewall-ready shell entry and Python orchestration reading root-private JSON parameters, resolving service UID dynamically, activating verified snapshot and checking live table. Unit invokes shell explicitly. Initial host activation pending operator test. Gate assumes endpoint stopped; activation and check use separate locks. Runtime monitoring, boot verification, systemd sandbox compatibility and actual endpoint traffic tests remain pending. No live addresses committed.

### Stage 3.6.5 verification
Initial production activation succeeded at 3bb17ee. Persistent parameters generated locally; active snapshot published; FIREWALL READY returned. Observed owned table with four dual-stack TCP/UDP ingress marking rules and three UID-scoped egress rules (reply exception and two blocked sets). Counters zero before endpoint startup. SSH listeners remained present and operator session continued. No live addresses recorded. Actual endpoint traffic, service startup sandbox, reboot restoration and runtime protection remain unverified.

## Stage 3.6.6 verification
First endpoint startup succeeded under custom systemd unit. ExecStartPre returned FIREWALL READY and endpoint runs as dedicated non-root identity. TCP and UDP listen on IPv4 wildcard port 443; IPv6 inbound listener not present. Owned egress rules remain loaded. Idle RSS 7216 KiB, CPU 0.0%, two tasks, unit peak memory 62.8 MiB including startup preparation. No critical startup errors observed. Autostart disabled. Real client traffic, QUIC, IPv6 outbound, ICMP configuration and runtime fail-closed still require verification. No deployment identifiers recorded.

## Stage 3.6.7 — initial live traffic evidence
Operator reported live egress counters: reply exception 1076 packets / 738833 bytes; blocked IPv4 192 packets / 11520 bytes; blocked IPv6 54 packets / 4320 bytes. Both destination sets matched and dropped real endpoint traffic. Individual website outcomes and protocol-specific behavior not yet reported; no claim of complete destination coverage. Stage remains open pending client observations.

### Stage 3.6.7 follow-up
Operator identified client bypass enabled during an unexpected website access. Server DNS sample showed all 18 returned addresses for four tested unwanted hostnames covered by snapshot, and none of ten addresses for control hostname covered. Subsequent counters: 3545 reply packets, 418 IPv4 drops, 88 IPv6 drops. Client website outcomes after bypass correction not explicitly confirmed; stage remains open.

### Stage 3.6.7 acceptance
Operator confirmed after disabling client bypass that tested unwanted websites became inaccessible while ordinary websites remained accessible. Basic live client acceptance passed, supported by dual-stack drop counters. This verifies tested destinations only; protocol-specific QUIC tests, runtime failure handling and reboot restoration remain pending. Client traffic outside the tunnel is outside server enforcement.

## Stage 3.6.8 — runtime watchdog draft
Added read-only live check, systemd oneshot with 15-second timeout and OnFailure stop unit, and timer with 30-second delay after check completion. Explicit systemctl stop suppresses automatic restart. Reactive protection only: traffic may escape between checks or during stop; not independent fail-closed. Timer failure or disablement is not covered. Initial healthy-path deployment test pending; destructive fault test deferred to a separate controlled step. Interval provisional pending measured overhead.

### Stage 3.6.8.1 verification
Watchdog units installed and manually invoked successfully. FIREWALL READY returned, oneshot completed normally, endpoint remained active. Wall-clock duration 0.939 seconds. Unit verification emitted unrelated XFS CPUAccounting deprecation warnings. Timer remains inactive; periodic operation and failure-triggered stop remain untested. Retain provisional 30-second interval.

### Stage 3.6.8.2 verification
Timer started manually, not enabled at boot. Three automatic checks completed successfully at approximately 31-second start-to-start intervals, each taking about one second. Endpoint remained active and counters were retained: 130467 reply packets / 706140207 bytes, 1022 IPv4 drops and 124 IPv6 drops. Failure-triggered stop and recovery remain untested. Next test should preserve blocking while inducing a harmless ruleset mismatch, avoiding deliberate exposure of live traffic.

### Stage 3.6.8.3 verification
Live watchdog reported ruleset mismatch, exited nonzero and triggered OnFailure stop service. Endpoint inactive, TCP/UDP 443 no longer listening, original egress rules retained and SSH listeners/session preserved. Repeated checks triggered repeated stop calls. Ubuntu Apport produced a secondary traceback for an uncaught Python exception; improve expected-error handling before recovery test. Endpoint remains stopped. This demonstrates reactive shutdown, not zero-leak protection.

### Stage 3.6.8.4 recovery preparation
Handle expected watchdog errors with concise stderr and exit status 1. Unexpected exceptions still fail the service. Recovery procedure pauses timer, drains watchdog/stop jobs, confirms mismatch with direct check, then starts endpoint through existing restore gate, verifies live table and resumes timer. Counters reset on table replacement. Operator verification pending.

### Stage 3.6.8.4 verification
Controlled recovery succeeded. Direct watchdog check reported concise mismatch and exit 1 without traceback. Endpoint startup restored owned table, removed test chain, returned FIREWALL READY and resumed IPv4 TCP/UDP listeners. Manual watchdog check passed and timer resumed. Recovery requires operator start; runtime protection remains reactive. Historical TLS SNI warnings unrelated to restoration. Boot persistence remains untested and disabled.

### Stage 3.6.9 boot verification
First reboot successful: endpoint and watchdog timer enabled and active, original snapshot retained, owned firewall restored, startup gate and watchdog passed, IPv4 TCP/UDP listeners present, SSH available, zero failed units. Watchdog began concurrently with endpoint startup; observed run succeeded but explicit ordering remains necessary to avoid a boot race. Post-reboot client acceptance not yet reported. Runtime protection remains reactive.

### Stage 3.6.9 ordering correction
Operator confirmed post-reboot client acceptance. Add After=trusttunnel.service and ExecCondition checking active endpoint to watchdog unit; avoid concurrent startup checks and repeated stop requests while inactive. Deployment and reboot retest pending. Optional website target requested for subsequent stage; not implemented yet.

### Stage 3.6.9.1 deployment verification
Updated watchdog unit installed with ordering and active-state condition. Endpoint remained active and manual watchdog verification passed. Repeat reboot deferred to final integration testing. Optional static website target planned; verify pinned upstream reverse proxy configuration before implementation.

### Stage 3.6.10 website preflight
Pinned upstream v1.3.1 documents reverse proxy origin and path prefix settings. Operator confirmed nginx and make absent, ports 80 and 8080 unused, endpoint owns IPv4 TCP/UDP 443, no reverse proxy configured. Optional package installation and loopback-only origin preparation pending. Same-host HTTP routing still requires verification.

### Stage 3.6.10.2 package verification
Nginx 1.28.3 and GNU Make 4.4.1 installed. Nginx remains masked and inactive, ports 80 and 8080 unused, endpoint active with existing listeners. Loopback origin configuration pending.

### Stage 3.6.10.3 origin preparation
Add loopback-only nginx static origin template. Initial local test uses a minimal HTML page; final content and endpoint routing remain pending. Disable only distribution default site on the dedicated test host, validate nginx configuration before starting. No endpoint configuration changes at this step.

### Stage 3.6.10.3 origin verification
Operator deployed actual static website instead of placeholder. Local HTTP returned 200, nginx active and bound only to loopback port 8080, endpoint retained TCP/UDP 443 listeners. Final endpoint active-state command was interrupted; verify before integration. Public routing and boot persistence remain unverified.

### Stage 3.6.10.4 reverse proxy verification
Configured upstream reverse proxy with loopback origin and root path prefix, retaining existing main host configuration. Local TLS verification succeeded, HTTP/2 returned 200 with actual website content, endpoint active and original public listeners retained. Nginx remains loopback-only. Watchdog invocation showed no visible error; external browser, client filtering regression and boot persistence still pending. No claim of traffic indistinguishability.

### Stage 3.6.10.5 optional website automation
Operator reports external availability. Add optional website script and Make target, reuse existing compatible reverse proxy, enable nginx, verify local origin and watchdog. Existing checkout reused without automatic update. Endpoint configuration backup on new section insertion; nginx changes are not fully transactional. Intended for dedicated host. Existing-installation test pending; clean-install and reboot verification deferred.

### Stage 3.6.10.5 post-setup verification
Nginx enabled and active, endpoint active with unchanged PID, local HTTPS HTTP/2 200, origin loopback-only, original public listeners retained. Operator supplied post-setup checks but not Make command output; exit status not independently confirmed. Clean-install, repeat execution and reboot tests remain pending.

### Stage 3.6.10.5 repeat execution verification
Operator reran make website: Ubuntu 26.04 preflight passed, nginx syntax and configuration tests passed, service enable completed, WEBSITE READY printed, exit status 0. Existing-installation repeat execution accepted. Stage 3.6 complete for current host; clean installation and reboot regression deferred to final testing. Next stage: operational Make targets.

### Stage 3.7.1 basic operational commands
Add start, stop, restart, status and logs Make targets using existing systemd units. Startup gate remains unchanged; stopping VPN leaves firewall and watchdog timer intact. Status is informational, not a health assertion. Logs show last 50 endpoint journal lines. Deployment verification pending.

### Stage 3.7.1 verification
Operator verified help, status, logs, stop, start and restart targets. Endpoint became inactive on stop and active on start/restart; nginx and watchdog timer remained active. Subsequent manual watchdog invocation reported FIREWALL READY and local HTTPS returned HTTP/2 200. Historical IP-as-SNI warnings observed, no current service failure. External client regression not repeated at this stage.

### Stage 3.7.2 firewall statistics
Add read-only stats target using verified active snapshot, shared snapshot lock and live nft JSON counters. Prefix counts describe snapshot, not independently verified kernel set contents. Counters reset on table recreation; not lifetime totals. JSON rule classification and live execution pending verification.

### Stage 3.7.2 verification
Operator ran make stats successfully against live nftables. Verified snapshot unchanged, 13889 IPv4 and 10016 IPv6 prefixes; reply counter 106 packets/40809 bytes, IPv4 drop 71 packets/4260 bytes, IPv6 drop zero. Live JSON classification passed on current host. Counters are not cumulative and zero drops do not establish filtering coverage.

### Stage 3.7.3 scope decision
Operator declined block/allow commands. Filtering remains mandatory; no supported bypass mode or persistent toggle will be introduced. Skip this stage and proceed to diagnostics.

### Stage 3.7.4 diagnostics
Add doctor target checking environment, endpoint, watchdog timer, verified snapshot and live firewall, endpoint TCP/UDP listeners, wizard certificate expiry and enabled optional nginx origin. Uses existing guard directly without invoking watchdog failure action. No service changes. Certificate path assumes current wizard layout; no external connectivity or certificate chain verification. Live test pending.

### Stage 3.7.4 verification
Operator ran make doctor on Ubuntu 26.04: all eight checks passed, DOCTOR OK, exit status 0. Local diagnostics accepted; external reachability and negative-path diagnostic tests remain unverified. Stage 3.7 closed with mandatory filtering and no toggle commands. Next: automatic IP list updates.

### Stage 3.8.1 manual update orchestration
Add update command with nonblocking outer update lock, temporary download directory, pre/post guard, baseline validation and existing transactional set coordinator. Unchanged snapshot skips kernel mutation when no pending marker. No endpoint restart requested. Failed downloads leave active data untouched; disk/kernel commit is not globally atomic, recovery failures remain possible and watchdog is reactive. Live verification pending; timer not yet installed.

### Stage 3.8.1 live verification
Manual update completed in 3.401 seconds with exit status 0. All sources fetched and validated; snapshot unchanged (13889 IPv4 and 10016 IPv6 prefixes). Endpoint PID and firewall counters unchanged; all eight doctor checks passed. Live changed-snapshot and download-failure paths remain unverified in the orchestration layer; transaction tests previously passed in isolation. Next: automatic update timer.

### Stage 3.8.2 scheduled updates
Add oneshot update service and persistent daily timer at 04:00 UTC with randomized delay up to 30 minutes. Reuse manual update module and shared update lock. Service orders after network-online and endpoint if queued; does not start endpoint. Existing firewall must pass guard. Failed refresh is logged; no automatic retry until next scheduled run. Installation and live verification pending.

### Stage 3.8.2 deployment verification
Operator started update service successfully: unchanged snapshot, 2.901 seconds wall time, 82.8 MiB peak memory. Timer enabled and active, next scheduled execution within configured window. All eight doctor checks passed. First calendar-triggered execution and persistent catch-up remain unverified. Scheduled update setup accepted on current host.

### Stage 3.9.1 certificate audit
Existing wizard-issued Let's Encrypt certificate is valid; certificate and key are root:trusttunnel mode 0640. Certbot and renewal timer absent, TCP port 80 has no listener. Plan standalone HTTP-01 renewal with a separate managed certificate and validated deployment hook. External port reachability and DNS still require verification. Existing endpoint certificate remains untouched during preparation.

### Stage 3.9.1.1 Certbot installation
Operator selected standalone HTTP-01 rather than webroot to keep renewal independent of optional nginx. Certbot 4.0.0 installed, packaged timer enabled and active, IPv4 DNS matches server, UFW inactive, all eight doctor checks passed. No endpoint restart. External HTTP-01 reachability remains to be verified using staging issuance.

### Stage 3.9.1.2 staging issuance
Standalone HTTP-01 dry run succeeded against Let's Encrypt staging. External challenge reachability verified. Production issuance and deployment hook remain pending; existing endpoint certificate unchanged.

### Stage 3.9.1.3 production issuance
Certbot production ECDSA certificate issued successfully and managed lineage present. All eight doctor checks passed. Endpoint still uses wizard certificate; deployment and renewal hook pending. No private material or live domain recorded.

### Stage 3.9.1.4 deployment preparation
Add single-main-host wizard-layout certificate deployment module and hook wrapper. Validate chain, hostname, expiry and key match; retain root-only backup; stop running endpoint during pair replacement, start and run doctor, attempt rollback on failure. Unrelated lineages skipped. Pair replacement is not crash-atomic; immediate service checks do not prove external TLS readiness. Live test pending before installing hook.

### Stage 3.9.1.4 deployment verification
Operator verified installed certificate serial matches managed lineage, both files root:trusttunnel mode 0640, local HTTPS HTTP/2 200 and all eight doctor checks passed. Deployment command output not supplied; rollback and crash recovery untested. Automatic hook installation remains pending.

### Stage 3.9.1.5 renewal verification
Deploy hook installed root-owned mode 0755. Certbot timer active; all eight doctor checks passed. certbot renew --dry-run --run-deploy-hooks succeeded and hook reported CERTIFICATE UNCHANGED. Stage 3.9.1 accepted on current host. Actual scheduled production renewal, changed-certificate renewal path and rollback remain unverified.

### Stage 3.9.2 — deferred backlog
Operator deferred endpoint upgrades until a future iteration. Backlog: manual upgrade from official releases, version selection, compatibility checks, binary backup, preservation of configuration and certificates, health verification and rollback. No automatic binary upgrades. No implementation in current scope. Proceed to backup and restore.

### Stage 3.9.3.1 backup preparation
Add root-only local gzip tar backup with certificate and snapshot locks, temporary archive and readback before publication. Includes endpoint directory, configuration, active snapshot, optional Certbot/nginx/site and project units. Contains secrets; not encrypted or offsite. Certbot internal writes and external edits are not covered by project locks; not a full machine snapshot. Restore and live verification pending.

### Stage 3.9.3.1 backup verification
Operator verified local archive with gzip -t, root:root mode 0600, and all eight doctor checks passed. Backup creation output and timing not supplied. Archive contents and actual restoration remain unverified. Next: controlled restore procedure.

### Stage 3.9.3.2 — deferred backlog
Operator deferred automated restore. Retain make backup. Future work: archive validation, safe extraction, explicit confirmation, pre-restore backup, service coordination, restoration and rollback tests. No restore implementation in current scope. Proceed to final installation integration.

### Stage 4.0.1 experimental installer
Fresh-only installer and make target integrate wizard, user, snapshot, filter, Certbot and units. Existing installation refused. Clean VPS tests deferred by operator. No base host firewall changes; partial failure recovery manual. Static and runtime validation pending. Not for production upgrade.

### Stage 4.0.2 source review
Reviewed installer against snapshot CLI, activation, certificate deployment and doctor. Tightened existing-unit refusal, socket inspection failure handling, bounded readiness retries and best-effort disabling of project units on startup failure. Source review only; syntax tooling and clean deployment not run. Partial state, upstream wizard behavior and external reachability remain unverified.

### Stage 4.0.3 documentation
Updated README, architecture and security to reflect actual experimental installer, upstream unpinned installation, management commands, maintenance, private backups, known limitations and deferred tests. No runtime changes. Alpha release pending.

## Independent audit of v0.1.0-alpha (main at df0fcf9)
Read-only source review of the whole repository against upstream TrustTunnel install.sh and v1.3.1 release archive, cloud-init 26.x sources and all six list sources (HTTP 200). 13 unit tests passed. No production changes. Clean-VPS installation still untested.

Verdict: NOT READY at df0fcf9; READY WITH LIMITATIONS after C1 and C2. Core firewall design (owned inet table, destroy+create in one transaction, dual-stack set replacement in one batch, shared store lock, content-addressed snapshots, namespace-rendered guard reference) is sound; no filter bypass found. The runtime watchdog is reactive (up to ~31 s unfiltered after ruleset flush), as documented.

### Critical
- C1 — installer always fails on a clean host. scripts/install.sh:3 sets umask 077, inherited through make and the upstream installer, whose `mkdir -p /opt/trusttunnel` then creates mode 0700 root:root (no chmod upstream). scripts/endpoint-user.sh fixes files and certs/ but not the directory, so `runuser -u trusttunnel -- test -r vpn.toml` fails (reproduced locally); the unit would also fail on WorkingDirectory. Production was installed manually without this umask. Fix: `chown root:trusttunnel /opt/trusttunnel; chmod 0750 /opt/trusttunnel` in endpoint-user.sh, or run the upstream installer with umask 022.
- C2 — certificate renewal can silently leave an expiring certificate. lib/cert_deploy.py:59-70 rolls back on any lib.doctor failure; doctor runs preflight (`dpkg --audit`, non-empty during unattended-upgrades; `cloud-init status --wait`, exit 2 when degraded since cloud-init 23.4), nginx/website and watchdog-timer checks, and a single listener check right after a Type=simple start. Certbot has already renewed the lineage, so the hook is not retried; the endpoint keeps the old certificate (at most 30 days left) and doctor warns only 7 days before expiry when run manually. Affects production. Fix: check only is-active and TCP/UDP 443 listeners with ~10 s retries; run cert-deploy.sh daily as an idempotent reconcile; add a doctor check that the deployed certificate equals live/<domain>/fullchain.pem.

### Important
- I1 — no ordering with nftables.service. Stock /etc/nftables.conf starts with `flush ruleset`; docs recommend a separate host firewall. `systemctl restart|reload nftables` removes tt_filter: up to ~31 s unfiltered, then the watchdog stops the endpoint until manual start. Fix: `After=nftables.service` and `PartOf=nftables.service` in trusttunnel.service (restart then stops the endpoint before flush and restores the table in ExecStartPre); document reload and manual `nft -f`.
- I2 — only /0 is rejected (lib/networks.py:24, lib/geoip.py:53). 0.0.0.0/1, 127.0.0.0/8, 10.0.0.0/8, ::1, fe80::/10 are accepted; --initial has no baseline bounds. Loopback in a source would break endpoint DNS (127.0.0.53) and the reverse proxy (127.0.0.1:8080). Fix: drop or reject non-global and multicast prefixes and the server's own addresses; absolute size bounds for initial snapshots.
- I3 — the 25% / factor-two guard (lib/snapshots.py:36-44) has no override, so an upstream restructuring makes updates fail forever. tt-update.service has no OnFailure; doctor checks neither snapshot age nor tt-update.timer or certbot.timer. Fix: explicit `make update FORCE=1`; doctor checks for snapshot age and enabled timers.
- I4 — certbot (install.sh:52), the most likely clean-VPS failure (DNS, provider port 80), runs after the wizard, user creation and nft activation; rerun is then refused and no recovery procedure exists. Not unsafe (endpoint not started). Fix: verify the domain A record matches the interface address before the wizard; document or script partial-install cleanup.
- I5 — upstream installer fetched from the master branch and latest endpoint release (Makefile:18); a config-format change would break install.sh:21-45. ADR 0001 pinning not implemented; the release ships trusttunnel_endpoint.sig. Fix: pin script by commit SHA and endpoint to v1.3.1, verify archive checksum.

### Minor (P2)
- Restart=on-failure with RestartSec=3 never reaches the default 5/10 s start limit: an ExecStartPre failure restarts forever (fail-closed, noisy). Set StartLimitIntervalSec/StartLimitBurst.
- Watchdog TimeoutStartSec=15s includes the blocking store-lock wait (nft_guard.py:25); a slow update may cause a false endpoint stop.
- After UDP conntrack expiry, the first server-to-client packet creates an unmarked original-direction entry and is dropped for blocked client addresses until the client sends again. Test with real QUIC; option: exemption on `meta skuid UID th sport 443`.
- Interface addresses in firewall.json are frozen at install; an IPv4 change silently breaks replies to blocked-range clients (fail-closed) and the watchdog does not detect it.
- website.sh:60 checks is-active immediately after restart (Type=simple), so the vpn.toml rollback practically never triggers; wait for listeners.
- No pruning of old snapshots, cert-* rollback directories (old private keys) or backup archives.
- Unit hardening: no LimitNOFILE (soft 1024; check /proc/PID/limits), RestrictAddressFamilies, ProtectKernel*, PrivateDevices, SystemCallFilter. List downloads and parsing run as root.
- Release hygiene: `make version` prints stage 3.2; README says pre-alpha, release notes alpha; systemd/README.md and config/README.md stale; lib/nft_emergency.py unused.
- install.sh:16 exits silently; git missing from dependencies although website.sh needs it; nothing verifies vpn.toml does not forward through an upstream SOCKS proxy, which would defeat IP filtering.

### Fix plan
- P0: C1, C2, then one real make install on disposable Debian 13 and Ubuntu 26.04 hosts.
- P1: I1–I5, version and documentation hygiene.
- P2: items above.
- Backlog: automated restore, endpoint upgrade, signature verification, alerting, independent fail-closed (for example a dedicated network namespace).

## Audit cross-check (main at d28ebfd)
Second read-only review. Code at d28ebfd is identical to df0fcf9 except this file, so all findings and line numbers above still apply and nothing is fixed yet. Checks ran in isolated network namespaces of a sandbox (kernel without IPv6, nftables 1.0.9, systemd 255): 13 unit tests, firewall_activate, firewall_guard and firewall_transaction passed; firewall_egress and firewall_replies were not run (no IPv6 in the sandbox). systemd-analyze verify and shellcheck reported no issues. No production changes; clean-VPS installation still untested. Verdict unchanged: NOT READY; READY WITH LIMITATIONS after C1 and C2.

### Additional verification
- Incremental update on real lists (13,889 IPv4 and 10,016 IPv6 prefixes, about 5,700 adjacent ranges merged by nftables): the guard matched the reference after A->B and B->A updates. The update held the store lock about 1.4 s, the guard about 0.7 s.
- v1.3.1 linux-x86_64 release archive: files owned 0/0, no directory entry (C1 holds), ships trusttunnel_endpoint.sig; observed SHA-256 29fd330eafab37eb8ab668dcbd57aa8f99b46e26b268e5dc9b416a483fadca97.
- Refuted: website.sh rollback keeps vpn.toml at 0640 root:trusttunnel (cp -a preserves attributes); archive ownership after extraction is safe.

### Confirmed and corrections
- C1, C2, I1-I5 and the minor items confirmed by source; C1 reproduced with the upstream code path (wizard binary not executed). I1's After=/PartOf= fix is preferred: it covers stop and restart; reload and manual `nft -f` remain.
- I5: the upstream master install.sh sets the endpoint version itself (1.3.1 at review time); the risk is the mutable branch, not "latest release".
- Watchdog lock wait: a list update holds the lock about 1.4 s; the realistic trigger is backup (I8).
- UDP option `th sport 443`: it widens the exemption to anything the endpoint sends from port 443 and relies on endpoint internals with an unpinned binary; if adopted, use `udp sport 443` and test with the pinned binary. Conntrack-expiry drop reproduced for IPv4.

### Additional findings
- I6 — the endpoint UID is not verified. The guard compares only the table and doctor only the PID. The upstream README and installer suggest installing trusttunnel.service.template, which runs as root without ExecStartPre; filtering (`meta skuid`) then silently stops applying while the watchdog reports FIREWALL READY and doctor DOCTOR OK. The same applies to a drop-in that changes User=. Fix: require the trusttunnel UID for every process in the unit's cgroup and verify the unit; warn in README.
- I7 — scripts/preflight.sh:19 treats cloud-init exit code 2 (degraded, since 23.4) as fatal: make install refuses such images and doctor fails permanently, which rolls back every renewal through C2.
- I8 — lib/backup.py:16-48 holds the exclusive store lock for the whole gzip-9 archive and read-back; the watchdog waits for it within TimeoutStartSec=15s and a timeout stops the endpoint. Measured about 8.6 MB/s; the endpoint binary alone is 19.6 MB.
- Minor: no TimeoutStopSec for the emergency stop (up to 90 s); lib/ is a namespace package that a regular `lib` package on sys.path shadows (reproduced); lock files in world-writable /run/lock; cert_deploy.py:28-29 returns silently on a lineage mismatch; Let's Encrypt limit of 5 identical certificates per week on repeated install attempts; make check misses openssl, unshare and runuser.

### Backlog
Tracked as GitHub issues.
- P0: #3 (C1), #4 (C2), #5 clean-host validation on Debian 13 and Ubuntu 26.04.
- P1: #6 (I6), #7 (I1), #8 (I5), #9 (I7), #10 (I8), #11 (I4), #12 (I2), #13 (I3), #14 release hygiene.
- P2: #15 start limit and stop timeout, #16 UDP after conntrack expiry, #17 address drift and unsafe vpn.toml options, #18 website.sh listeners, #19 retention, #20 hardening and code hygiene.
- Backlog: #21 event-driven watchdog and independent fail-closed, #22 alerting, #23 endpoint upgrade, #24 automated restore.

## C1 remediation (#3)
Keep umask 077 for wizard secrets. Reject unsafe directory and executable ownership, type or mode before granting the service group access to both at 0750. The isolated permission test uses a temporary tree and stubs account management, ownership changes and the service-user probe. Real user access and clean installation remain part of #5.

## I6 remediation (#6)
Watchdog and doctor check the loaded unit properties, mandatory startup gate, MainPID membership and all four Linux UIDs of each process in the service cgroup. Unsupported drop-ins, child cgroups and unreadable process state fail the check. The watchdog uses the existing OnFailure stop action. Doctor remains read-only. This is a periodic observation, not continuous enforcement. Fixture tests cover root, changed unit settings, PID and UID mismatches and propagation of watchdog failure. Live systemd output and actual stop behavior with a modified unit still require target-host validation.

## Retrospective verification entries for #3, #4 and #6
- #3 and #4 reached main via PRs #26 and #27. Verified the combined main tree at 53ddd3d with 17 passing Python tests and the isolated endpoint permissions check. No VPS changes.
- #4 added endpoint-only readiness retries, a persistent twice-daily certificate reconciliation timer, installer and backup integration, fullchain comparison and a 21-day doctor threshold. Fixed the temporary-path fixture after two test errors. Simulated website failure, rollback, retry, unchanged deployment, PID matching and timeout passed. Bash syntax, systemd-analyze verify and calendar checks passed. Live Certbot renewal and timer execution remain untested.
- #6 committed directly as 2ea9575. Verified the remote tree, 22 Python tests under both available interpreters, the isolated permissions test and static verification of watchdog and stop units. No live stop test.

## I1 systemd ordering (#7) — implementation and static verification
- Starting from 2ea9575, reviewed the endpoint and watchdog units and systemd.unit dependency semantics. Added After and PartOf for nftables.service, retaining the existing startup gate. No new dependency pulls nftables into a standalone endpoint start. Documented existing-host unit installation, separate stop/start behavior, reload and direct nft limitations and table-scoped maintenance in README.
- Direct systemd-analyze verify of the installed-style unit could not resolve the absent endpoint executable. Added tests/nftables_ordering.sh using a temporary copy with a placeholder executable and a synthetic nftables unit. No commands from the units are run.
- Bash syntax and bash tests/nftables_ordering.sh passed on systemd 257. Verified both loaded dependency edges and the startup gate. Negative controls on temporary copies with After or PartOf individually removed both failed as expected. python3 -B -m unittest discover -s tests passed all 22 tests. unshare -Ur bash tests/endpoint_user.sh passed.
- No live systemd manager, nft executable or test VM available here. No host rules, installed units or VPS changed. Keep #7 open for VM acceptance. On a disposable target with a flushing nftables configuration, observe stop, flush, restore and endpoint start ordering during restart and check for any interval with the endpoint running without tt_filter. Also verify stop propagation and explicit recovery. Reload and direct ruleset flush remain outside this protection.

## I5 pinned endpoint installation (#8)
- Reviewed issue #8, AGENTS.md, the Make target and upstream scripts/install.sh. Resolved v1.3.1 to 113cdc89559b9d2698e1477b3d0af89e95c0b7cf through GitHub. Downloaded the official Linux x86_64 archive independently and computed SHA-256 29fd330eafab37eb8ab668dcbd57aa8f99b46e26b268e5dc9b416a483fadca97, matching the prior audit. Inspected archive contents and pinned the script digest alongside the archive in config/trusttunnel.sha256.
- Replaced moving-branch execution with HTTPS downloads into a private temporary directory, a complete manifest comparison, and upstream -V 1.3.1 -p with the verified local archive. The tagged script defaults to 1.1.0 and uses the supplied archive when -p is present. Reject existing destinations including symlinks. Updated make check, README, architecture, security and alpha notes.
- Checked make -n install-trusttunnel. Ran the wrapper against official downloads as an ordinary user in a temporary directory. Extraction succeeded and trusttunnel_endpoint --version returned 1.3.1. Replayed the official files via a local curl stub with one byte appended to the archive. SHA-256 mismatch stopped installation before destination creation.
- bash tests/install_endpoint.sh passed for valid fixtures, corrupt script, corrupt archive, incomplete manifest and existing destination. All 22 Python tests, unshare -Ur bash tests/endpoint_user.sh and bash tests/nftables_ordering.sh passed.
- No wizard, system service, clean VPS installation or deployment performed. Detached signature verification remains deferred. No release artifacts committed.

## I7 cloud-init preflight (#9)
- Reviewed #9, bootstrap, preflight and the doctor environment probe at 617cafd. Checked https://docs.cloud-init.io/en/latest/explanation/return_codes.html for the status semantics introduced in 23.4.
- Reproduced the failing preflight with the new fixture before changing the script. Keep the environment probe and wait for cloud-init when present. Exit 2 now warns on stderr so doctor users can see it even when stdout is captured. Exit 1 and unexpected failures still block preflight. Updated README with the diagnostic command.
- sh -n scripts/preflight.sh and bash -n tests/preflight.sh passed. bash tests/preflight.sh passed ten cases using Debian 13 and Ubuntu 26.04 metadata and stub commands (absent, 0, 2, 1, 127 for each). No actual cloud image or VPS modified or tested.
- All 22 Python tests passed, along with tests/install_endpoint.sh, tests/endpoint_user.sh in a user namespace and tests/nftables_ordering.sh.

## I8 backup and watchdog contention (#10)
- Reviewed issue #10 and list/certificate lock users at 6f3d61b. Statistics already used shared access. Switched guard and backup to shared list locks, retaining exclusive writers and separate certificate serialization. Backup stages only verified pointer and snapshot files, releases the lock, rechecks the copy and archives it under the original paths. No watchdog timeout change.
- Added regression tests for simultaneous readers, writer exclusion during copying, exclusive snapshot replacement and deletion during archiving, archive consistency, corruption rejection and staging cleanup. All 25 Python tests passed. Shell checks for preflight, pinned installation, endpoint permissions (user namespace) and nftables ordering passed.
- Separate local two-process experiment with real flock, temporary paths, simulated root and mocked nft output. Fixed a double-prefixed temporary path in the first test harness attempt. With a 17-second pause during archive creation, guard checks at the start and after 15.2 seconds completed in approximately 5.5 ms and 1.9 ms while backup was still running. Backup completed in 17.07 seconds with archive mode 0600. These timings isolate lock behavior and do not measure real nftables execution.
- Updated architecture notes. No VPS changes or live systemd watchdog checks. CPU, storage pressure and long exclusive writers can still affect watchdog timing.

## I4 installation preflight and recovery (#11)
- Confirmed main at 732c572 after #10. Reviewed #11, installer state, service setup and cleanup boundaries. Checked Let's Encrypt exact-set limits and Certbot lineage deletion guidance. Added docs/INSTALL_RECOVERY.md and linked it from README. Recovery prefers preserving valid certificates and quarantining known project files. There is no automatic deletion or rollback.
- Prompt for the lowercase endpoint hostname before storage preparation and the wizard. Require all system-resolved IPv4 answers to match the default interface. Recheck the wizard hostname and network before writing firewall.json, preserving global IPv6 addresses. Report an existing tt_filter explicitly and propagate failed table enumeration. Local resolver results cannot prove public DNS or port 80 reachability.
- Bash syntax and inline Python compilation passed. Temporary shell fixtures distinguished tt_filter from a similarly named table. A temporary wizard fixture rejected a different hostname before writing firewall.json. All 29 Python tests passed, including hostname validation, failed and mixed DNS answers, dual-stack addresses and ambiguous routes. Preflight, installer pinning, endpoint permissions and ordering shell checks passed.
- No live wizard, ACME issuance, clean VM recovery or VPS changes. Full fresh-host acceptance remains tracked in #5.

## I2 destination feed admission (#12)
- Reviewed #12, IANA special-use registries, both decoders, fetch, storage, activation and update paths at 4dbcb93. Fetched both ipverse families and checked XTLS against its checksum before and after the change. The merged candidate had 13,888 IPv4 and 10,018 IPv6 prefixes, shortest /13 and /29, covering 47,387,821 IPv4 addresses and about 13,795 IPv6 /32 equivalents.
- Added conservative normalized union checks and documented the chosen count, coverage and length thresholds in SECURITY.md. Initial and subsequent staging also reject overlaps with configured or live local addresses before writing. Retained the existing relative validation and snapshot recovery path. Moved miniature documentation-address fixtures into tests to isolate them from production admission.
- Initial synthetic bounds test inadvertently included 10/8 and was correctly rejected. Moved the synthetic range and reran all 33 Python tests successfully. Shell tests for preflight, pinned installation, endpoint permissions and ordering passed. Syntax checked the fetch script and three changed firewall namespace tests.
- The sandbox denied netlink address enumeration, including in an isolated namespace. Used a temporary ip stub for staging the freshly downloaded candidate through the CLI. Initial and baseline staging returned the same snapshot. Injected local addresses from each family were rejected before store creation. No real nftables namespace tests, live VPS checks or deployments. No downloaded feeds committed.

## I3 explicit change override and update diagnostics (#13)
- Reviewed #13 at b546141, including both relative checks and the fresh installer order. Added make update FORCE=1 for one manual refresh. The updater logs the override to stderr and syslog, skips relative comparisons at staging and transaction time and retains feed policy, verified snapshot, guard, rollback and locking checks. Scheduled invocation unchanged.
- Added atomic update.json records under the private list store for running/interrupted, failed and successful attempts. A successful unchanged refresh records freshness without touching the pointer. Doctor checks the active ID and age against max_list_age_hours in firewall.json (default 72), using pointer time before the first tracked refresh. Failed or incomplete attempts fail diagnostics, including during an ongoing refresh. Doctor also checks persistent enablement and activity of all four timers. Install enables timers before doctor so these checks can pass.
- make -n update with omitted FORCE, FORCE=0 or environment-only FORCE=1 used the ordinary command. Only explicit command-line FORCE=1 selected --force in these tests. Bash installer syntax passed. All 39 Python tests and the four shell checks (preflight, pinned installation, endpoint permissions, ordering) passed. Synthetic end-to-end refresh with mocked downloads, host inspection and kernel operations accepted a large change only when forced and rejected local overlap and count violations even then. Tests also covered corrupt snapshots, logging, stale/unchanged refreshes, failures and timer state.
- Updated README. No live systemd, syslog delivery, real firewall changes or VPS installation tested. A forced refresh fetches the latest upstream data again. No out-of-band alerting added.

## Release hygiene (#14)
- Reviewed #14 at 04d9db4 against Make targets, release notes, unit files, source modules, script entry points, templates and tests. The test directory is now a Python package. Confirmed nft_emergency.py is used by the reply namespace test and its unit test, and documented its limited role.
- Aligned README, make help and make version with 0.1.0-alpha. Documented Git revision lookup separately. Replaced placeholders in all six directory guides and updated ADR 0001 to distinguish implemented decisions from deferred work.
- Verified exact make version output both in the checkout and with the Makefile outside Git. Checked make help and 31 local Markdown links. Ran all 39 Python tests and the six-test tests.test_update_state module separately. Preflight, pinned installation, endpoint permission and systemd ordering checks passed. Bash syntax checked all five network namespace scripts without privileged execution.
- No tag or release published. No service, VPS or runtime configuration changes. The clean-host installation and live nftables restart checks remain pending.

## Endpoint restart and stop limits (#15)
- Reviewed #15 at 077adc3, the watchdog OnFailure chain and systemd.unit and systemd.service semantics. Set five starts per 60 seconds with the existing three-second retry delay. This limits rapid failures including ExecStartPre failures. Slow recurring failures may still retry. Documented recovery after correcting the cause.
- Set TimeoutStopSec=10s on trusttunnel.service, the owner of the processes stopped by the helper. This applies to every stop and excludes watchdog detection time. Kept systemd's normal SIGTERM and SIGKILL escalation.
- Verified cached upstream files against config/trusttunnel.sha256. Ran the pinned 1.3.1 binary as an ordinary user with temporary credentials and a self-signed certificate on loopback. Three idle runs and three with an open TLS connection all exited on SIGTERM (return code -15, observed wait 1.35–4.78 ms). Removed temporary credentials and key material. No evidence of graceful draining of active VPN sessions.
- systemd-analyze verify passed for the endpoint with the temporary executable path and the watchdog and stop units. Added two unit policy tests. All 41 Python tests and four local shell checks passed. No live systemd restart loop, stuck-process escalation, real QUIC load or VPS changes tested.

## QUIC idle investigation (#16) — partial, kernel reproduction pending
- Reviewed the marked reply rule, existing namespace tests and upstream 1.3.1 commit 113cdc89559b9d2698e1477b3d0af89e95c0b7cf. The QUIC multiplexer sets the idle timeout from client_listener_timeout_secs (default 600). Local kernel UDP timeouts read 30 and 120 seconds. Documented the requirement to keep tracking enabled on TCP/UDP 443. Retained the UID, direction and mark requirements. Strengthened the generator test against blanket port exceptions.
- Used a temporary loopback HTTP origin, certificate and pinned endpoint. Corrected an initial certificate fixture typo. A curl HTTP/3-only request completed with 200 after 130 seconds. A separate OpenSSL QUIC client also received the delayed response. A loopback UDP relay measured timing and sizes only. Both clients sent packets roughly every 15 seconds, so neither long request established kernel expiry. Removed temporary key material.
- Added tests/quic_idle.sh with SHA-256 verification. Unprivileged control passed twice with immediate and eight-second delayed HTTP/3 responses. Invalid archive and non-root kernel invocation rejected. Bash syntax checked both outer and nested scripts. All 41 Python tests and the prior four local shell checks passed.
- The disposable VM mode shortens UDP timeouts inside an isolated endpoint namespace and checks for a delayed response drop. It was not run here: nft is absent, network administration is unavailable and no disposable VM is attached. Keep #16 open. No production firewall changes, host sysctl changes, authenticated tunnel test or VPS deployment.

## Interface drift and forwarding policy (#17)
- Reviewed #17 at 30b4a2e and TrustTunnel 1.3.1 source at 113cdc89559b9d2698e1477b3d0af89e95c0b7cf, including serde defaults, the wizard composer and configuration examples. Accepted omitted settings using pinned direct/false defaults. Reject SOCKS5, ambiguous forwarding, private access, incorrect types and malformed TOML. Both installation and doctor use the same check without echoing TOML values.
- Reused the installer network discovery in doctor. Compare the default IPv4 interface and normalized global-scope IPv4/IPv6 address sets. Report per-family changes without listing addresses. Documented recovery and scope. No automatic changes to the watchdog or existing configuration.
- Bash syntax passed. Exercised the embedded installer check against three temporary unsafe or malformed configurations. Each failed without creating firewall.json or exposing the test value. All 49 Python tests and four local shell checks passed. New tests include equivalent IPv6 notation, address additions and removals, interface changes, malformed settings and simultaneous diagnostic failures.
- Used fixture network and service data. No live address changes, VPS deployment or kernel namespace tests.

## Website readiness and rollback (#18)
- Reviewed #18, website setup, endpoint health checks and dependency handling at b47a0de. Reused the bounded endpoint readiness check as a Python module command. Check active state and TCP/UDP listeners for MainPID before the watchdog and again before success. Parse the proxy section once. Stage vpn.toml replacements in the same directory and preserve file metadata.
- If restart or initial readiness fails after adding the proxy, restore the previous file and retry startup once, clearing the failed state only for start-limit-hit. Report recovery status and fail website setup in either case. No extra restart after a failed watchdog or final check. nginx and site files remain outside rollback. Added Git to dependencies and make check, plus a 120-second dpkg lock wait and package retries for nginx.
- Temporary fixtures exercised first and repeated setup, restart failure, readiness timeout, successful and failed recovery, watchdog failure and late readiness loss. Checked mode 0640 and temporary file cleanup. A separate module invocation with stub systemctl and ss retried both sockets after a UDP PID mismatch. Bash and POSIX syntax checks, all 52 Python tests and the four local shell checks passed.
- No live nginx or apt changes, real systemd restart, public HTTPS test or VPS deployment.

## Local retention (#19)
- Reviewed #19 at 549495e, snapshot commit and pending recovery, certificate rollback, archive publication and lock order. Chose configurable defaults in config/retention.json: three extra snapshots, seven archives, seven days for older certificate pairs and 24 hours for abandoned staging. No standalone deletion command or timer.
- Record the previous activation independently of file age. Cleanup follows successful refresh, changed certificate deployment or verified archive publication under the relevant locks. Protect active and previous snapshots, skip pending transactions, defer busy stores and reject unsafe layouts. Documented migration, grace periods and retained private keys.
- Corrected an initial test mock lacking a function name. All 59 Python tests passed, including repeated activation, invalid or missing history, pending transactions, contention, grace periods, symlinks, unexpected files, invalid policy and failed certificate deployment. Four local shell checks passed. In a user namespace with temporary paths, nine successful archive runs kept the latest seven with expected content and mode 0600. A deliberately failed tenth backup preserved all seven.
- No live data or VPS touched. Cleanup runs on subsequent successful operations and can be deferred by errors. No production disk-pressure or crash tests.

## Hardening and code hygiene (#20) — target-host checks pending
- Reviewed #20 at f5bf96e. Added the local lib package marker and tested precedence over shadow packages. tests already had a marker. Moved install, dependency, website, update and shared certificate/backup locks to root-only /run/tt-server with a common helper. Warn on lineage mismatch without printing paths. Replaced the unused GPG tool check and dependency with actual requirements including OpenSSL, util-linux tools and systemd-run.
- Moved network fetch, checksum checks, decompression and source parsing to a transient DynamicUser worker for root calls. The privileged side accepts bounded normalized lists and checks them again. Direct non-root retrieval passed with 13,888 IPv4 and 10,018 IPv6 prefixes. Replayed that data through the bounded pipe with a simulated launcher. Tested worker refusal of root, failed and oversized output, malformed data and no privileged fallback.
- Applied the proposed endpoint sandbox controls while retaining the privileged firewall gate and netlink. On systemd 257 the offline exposure score changed from 6.0 to 3.6. Verified units against a temporary verified 1.3.1 executable path and separately validated an equivalent worker unit. Configuration checks do not establish live service compatibility.
- Checked pinned endpoint/src/main.rs and sampled /proc on two local non-root runs with 128 concurrent HTTP/2 TLS connections each. Initially requested soft limits 1024 and 4096 both became 16384, the sandbox hard limit. Observed 11 descriptors at idle, 139 under load and 11 after disconnect. Kept LimitNOFILE inherited because the endpoint already raises its soft limit up to 65536 when permitted. Temporary test keys were removed.
- All 65 Python tests, preflight, pinned installation, endpoint permissions, runtime locks and ordering checks passed. Checked shell syntax and make -n check. Updated upgrade cautions and VM verification instructions. No VPS changes. Keep #20 open until the installed sandbox, privileged startup, real systemd-run worker and service limits under representative traffic are verified on a target host. The local environment does not run systemd as PID 1.

## Isolated installer rehearsal (#5) — clean-host acceptance pending

- Matched the open non-backlog issues against the previous audit and main. Checked local isolation support. No systemd PID 1, usable user manager, KVM or QEMU was available here. No VPS actions.
- Added tests/install_flow.sh and documented its prerequisites and boundaries. Each case runs make install in fresh user, mount and network namespaces with temporary system paths. Kept the real Makefile, installer, storage preparation, lock handling, wizard output validation and unit copies. Simulated external commands and component jobs. Corrected the test's unit comparison path during development.
- Passed ten cases covering success after a doctor retry and refusal on repeat, occupied UDP 443, existing filter, wizard failure, hostname mismatch, initial firewall failure, Certbot failure, endpoint start failure, timer failure and exhausted doctor retries. Checked cleanup requests and scratch directory removal. No production code changes.
- Bash syntax, all 65 Python tests, preflight, pinned installation, endpoint permissions, runtime locks and static unit ordering passed. Keep #5 open for the real bootstrap, wizard and full acceptance checklist on clean Debian 13 and Ubuntu 26.04 hosts. Simulated service calls do not verify runtime behavior.

## Observing service restart ordering (#7) — VM run pending

- Rechecked the GitHub acceptance criterion, current main, installed-unit expectations, startup gate and doctor checks. Existing unit dependencies and global flush warnings remain unchanged.
- Added a read-only observer and disposable-VM instructions in tests/README.md. The operator controls the single restart separately. The observer checks loaded dependencies, startup gate, changed service invocations and table handle, and stable doctor results before and after the restart. It compares systemd monotonic timestamps against the start of observation and requires the complete nftables restart inside endpoint downtime.
- Added six local tests for order, overlap, stale and tied timestamps, unchanged invocations or table, changes during doctor, missing loaded settings and handle parsing. All 71 Python tests and bash tests/nftables_ordering.sh passed.
- This environment lacks systemd as PID 1 and nft. The live observer has only been tested with simulated inputs. No VPS actions, service restarts or firewall changes. Keep #7 open until a disposable VM run with a known flushing configuration. The observer checks service transitions and table replacement without continuous packet tracing.

## Measuring QUIC silence before the reply (#16) — kernel test pending

- Checked the issue, existing marked-reply policy and previous idle experiment. Local UDP timeouts were 30 and 120 seconds. Network namespace setup hit a netlink permission error and nft is unavailable. No host timeout, production filter or VPS changes.
- Added a client-side UDP relay for the delayed curl HTTP/3 request. It compares bidirectional packet timestamps with the origin's monotonic request and reply times. The probe rejects missing handshake activity and gaps of four seconds or less. Added tests for keepalives, exact thresholds, missing traffic and timing boundaries.
- Updated the disposable-VM test and test guide. First require a successful delayed response without additional IPv4 drops at 30 seconds. Then use a distinct source port with both namespace timeouts set to four seconds, checking readback, measured silence, origin completion, curl timeout, a drop increase and a successful fresh request.
- Downloaded and verified the pinned 1.3.1 archive against the repository SHA-256. Two unprivileged loopback controls measured 8.000 and 8.001 seconds of silence. A temporary paired control using the two VM probe ports measured 8.000 seconds each. All received HTTP/3 responses. Both shell layers passed syntax checks and all 74 Python tests passed.
- These intervals exceed the proposed four-second VM threshold only. No kernel expiry or authenticated tunnel traffic was demonstrated. Keep #16 open pending the namespace run. No blanket UDP source port exception was added.

## Installed sandbox and descriptor observations (#20) — VM run pending

- Matched the open issue to main and checked the existing identity diagnostics, unit and transient fetch path. Added tests/runtime_hardening.py and target instructions. No changes to installed service behavior, limits, active lists or filtering.
- The VM check compares the installed unit with the checkout, checks manager state and doctor, compares mount namespaces, reads main process privilege and seccomp fields and samples descriptor usage and limits. It rejects changed invocations or limits. Optional --feeds calls the real candidate preparation path as root to exercise the DynamicUser worker without activating a snapshot.
- Verified non-root rejection. Downloaded the pinned 1.3.1 archive and verified its SHA-256. Used a temporary loopback variant of the QUIC fixture to run the new process reader on the non-root binary. Observed soft and hard limits of 16384, with 11 descriptors at idle, 139 during 128 concurrent TLS connections negotiating h2, then 11 after disconnect. HTTP/3 control passed with 8.000 seconds of silence. Removed the temporary harness and archive.
- Added six tests including rejected capability masks, changed invocation, stale unit and candidate cleanup after success or failure. All 80 Python tests, preflight, pinned installation, ten install flow cases, endpoint permissions, runtime locks and static ordering passed.
- PID 1 here is not systemd. The local process inherited the execution environment's restrictions. Keep #20 open pending real systemd startup, transient worker execution and loaded endpoint observations under representative client traffic. No VPS actions.

## Real kernel reproduction of delayed QUIC loss (#16) and firewall checks

- Checked GitHub issues and main at 245fa14. No new audit tasks appeared. Built a disposable local QEMU 10.0.13 TCG guest without a physical or emulated external NIC. Verified Debian trixie InRelease with the archive keyring, checked the package index and downloaded package hashes, and verified the pinned endpoint 1.3.1 archive. Used a temporary initramfs with Debian kernel 6.12.117+deb13-cloud-amd64, nftables and isolated veth namespaces. No VPS, host firewall or host sysctl changes.
- Initial guest attempts lacked automatic veth loading. Prepared module metadata and loaded veth, nf_tables, nft_ct and nf_conntrack explicitly. Two immediate HTTP/3 attempts then failed with curl 95. A diagnostic delay allowed the origin to start. Replaced that workaround with an explicit bound HTTP server readiness message and checks for both processes and the UDP listener in tests/quic_idle.sh.
- The diagnostic run saw eight IPv4 drops. Repeated with the exact updated script in the VM. The delayed response succeeded after 8.002 seconds of measured silence with both UDP tracking timeouts at 30 seconds. At four seconds, the origin responded after 8.001 seconds of silence, curl timed out with zero bytes, the blocked IPv4 counter increased and a new request succeeded. Kernel reproducer exited 0. Unprivileged control also passed with 8.000 seconds of silence. Checked both shell layers and all 80 Python tests passed.
- Ran all five namespace firewall scripts in the guest. Egress passed 16/16 and replies including emergency isolation passed 12/12. Activation, offline restoration, preservation of unrelated tables, guard rejection and recovery, dual-stack updates, atomic rejection, coordinator rollback and pending recovery passed. Missing-table and nonexistent-set diagnostics were expected negative cases.
- Documented the confirmed availability limitation in docs/SECURITY.md. Kept #16 open because the packet loss persists. No blanket port exemption or production timeout changes. This HTTP/3 reverse proxy test used a blocked IPv4 client and accelerated timeouts. It does not measure authenticated VPN traffic at host defaults. The temporary guest had no running systemd manager and was not a clean target installation.

## Re-audit after remediation (main at ae42a6c)

- Third read-only review, comparing main against the earlier audit at df0fcf9 and d28ebfd. All 22 audit issues were checked against the code: 14 were closed by the maintainer and 8 remain open. No VPS or production changes.
- The sandbox runs systemd 255 but not as PID 1, has nftables 1.0.9 and its kernel lacks veth and IPv6. Results there:
  - All 80 Python tests passed.
  - Preflight, pinned installer, endpoint permissions (user namespace), runtime locks and static ordering passed.
  - All ten install-flow cases passed as an unprivileged user. This sandbox resolves python3 through /etc/alternatives, which the test hides under tmpfs, so a test copy symlinked python3 inside the namespace.
  - firewall_activate, firewall_guard and firewall_transaction passed. firewall_egress and firewall_replies were not run because the kernel lacks veth and IPv6.
  - systemd-analyze verify of all units with a placeholder executable produced no output. Offline exposure of the endpoint unit is 3.6.
  - shellcheck 0.11.0 was clean except for scripts/endpoint-user.sh (see the nit below).
- Pinned upstream files:
  - Independently downloaded the commit-pinned install.sh and the v1.3.1 archive. Both SHA-256 digests match config/trusttunnel.sha256.
  - The archive holds the binary, its .sig, LICENSE and the service template.
  - `--setup-wizard` exists in 1.3.1.
- Fetched the live feeds through lib.fetch_lists as an unprivileged user. 13,892 IPv4 and 10,018 IPv6 prefixes passed the absolute admission policy. The data was deleted, not committed.
- No secrets or downloaded lists in the new commits.

### Closed issues verified
#3 (C1), #4 (C2), #6 (I6), #8 (I5), #9 (I7), #10 (I8), #11 (I4), #12 (I2), #13 (I3), #14, #15, #17, #18 and #19: each fix is present in code and covered by tests, so the closures stand. The I1 ordering fix for #7 is also in the unit. Live behavior remains unverified, as each remediation entry states: wizard, Certbot, timers and real restarts.

### New findings
- #28 (P2, regression from #6): a watchdog check that overlaps a legitimate endpoint restart fails, and OnFailure stops the new instance with no automatic recovery. Such restarts include certificate deploy or reconcile, make restart, make website, an nftables restart and a crash restart.
  - When the unit is inactive, ControlGroup is empty, so check_identity fails.
  - During start-pre, MainPID=0 and the root startup gate is in the cgroup, so check_identity fails.
  - During an nftables restart, the flush can land inside the guard comparison.
  - Shown with stubbed systemctl, cgroup and /proc fixtures. Not reproduced on live systemd.
- Nit: `[ ! "$2" "$1" ]` in scripts/endpoint-user.sh works at runtime, but shellcheck cannot parse it, so the rest of that file is no longer linted. Use explicit `-d`/`-f` tests.

### Open issues
No open issue is obsolete, so none was closed.
- #5 remains the release gate. Add these checks to the clean-host run:
  - tests/nftables_restart.py (#7) and `tests.runtime_hardening --feeds` (#20).
  - A tt-cert-reconcile.timer run.
  - Absence of vendor service drop-ins on the stock image, because check_identity rejects any DropInPaths.
  - Whether the wizard itself issues a certificate, which counts against the Let's Encrypt budget.
- #7 and #20: the code is complete. Only their VM acceptance runs remain, and these can be folded into the #5 run.
- #16: all three action items are done (kernel reproduction, notrack guidance, exemption deferred). The packet loss persists by design. The owner decides whether to keep the issue as a known limitation or close it as not planned.
- #21: PartOf covers systemd stop and restart. Reload, direct `nft -f`, event-driven detection and a re-check before stopping (see #28) remain.
- #22, #23 and #24 are not implemented and still apply. Backups still do not record the project revision (#24).

### Verdict
The P0 code defects C1 and C2 and every P1 item are fixed in code. Release remains gated on #5. Once #5 passes on clean Debian 13 and Ubuntu 26.04 hosts, the verdict is READY WITH LIMITATIONS. #28 fails closed and is unlikely per restart, so it does not block the alpha, but it should be fixed before unattended production use.

## 2026-12-14 — Phase 1.1 (#28)

- Watchdog skips non-active units and rechecks the invocation after identity or table failures. An unchanged active instance or unreadable properties still fail closed. No change to doctor, the checks, OnFailure or units.
- Passed locally: `python3 -B -m unittest discover -s tests` (87 tests), preflight, install_endpoint, install_flow (10 cases), endpoint_user and runtime_locks under unshare -Ur, nftables_ordering and git diff --check. No shell or unit changes requiring lint or unit verification.
- Stubbed systemd and temporary cgroup/proc fixtures only. No servers, VM restart loop, live stop/recovery or privileged network tests. #28 remains open for Phase 2. A restart after the last state read can still race the stop job.

## 2026-12-14 — Phase 1.2 (ShellCheck follow-up)

- Reproduced SC1073/SC1072. Replaced the dynamic test operator with explicit directory and regular-file tests. Added negative tests for both wrong types. Ownership, modes and symlink rejection are unchanged. Documented optional lint and scoped SC2016 to the runuser command because the inner shell expands $f.
- Passed locally: ShellCheck 0.11.0 (`shellcheck -x bootstrap.sh scripts/*.sh tests/*.sh`), `python3 -B -m unittest discover -s tests` (87 tests), preflight, install_endpoint, install_flow (10 cases), `unshare -Ur bash tests/endpoint_user.sh`, runtime_locks under unshare -Ur, nftables_ordering and git diff --check.
- No unit changes, separate systemd-analyze verify, privileged network checks, VM tests or server operations. Phase 2 pending owner approval.

## 2026-12-21 — Caddy L4 baseline (0.1–0.4)

Read-only host checks with systemctl, ss, free, df, vmstat, nft and certificate metadata. See [progress](PROGRESS.md) for measurements and unresolved renewal and recovery checks. Existing relay and proxy services were active. The proxy uses a wildcard listener protected by an input drop outside loopback. Preserve that rule. No service changes, external probes, recovery drills or VPN tests.

### 2026-12-21 — baseline follow-up

Host journal confirms automatic TLS management, issuance and ACME renewal information retrieval. Renewal itself remains untested. The relay installer replaces Caddy with a stock binary. SSH and all three services active. Owner confirms independent console access. No load or recovery tests.

Candidate for 1.1 based on module metadata only — [caddy-l4 v0.1.2](https://proxy.golang.org/github.com/mholt/caddy-l4/@v/v0.1.2.mod) declares Caddy v2.11.4. No build or SNI tests yet.

1.1 harness preflight only. Python import and direct loopback TLS connections to both synthetic backends passed with Caddy launch stubbed. Build, routing and negative SNI tests pending.

### 2026-12-21 — 1.1 isolated SNI check

Initial run 50907146767 failed before build because GOPATH was under the module root. After separating the source directory, [job 157142787324](https://github.com/ilyakaverin/tt_server/actions/runs/50907327608/job/157142787324) passed on c19fa1f. Verified module checks, TLS passthrough to two synthetic backends, h2 negotiation and rejection of missing and unknown SNI. No HTTP/2 application, VPN or Telegram traffic tested.

### 2026-12-21 — 1.2 pinned endpoint behind Caddy

Run 50908155265 sampled closed connections. [Corrected run](https://github.com/ilyakaverin/tt_server/actions/runs/50908654878/job/157147336263) passed HTTP/2 CONNECT _check (200 valid, 407 wrong or missing credentials) with only HTTP/2 enabled and the IPv4 UDP port free. The established TCP peer is Caddy. Source IP bans on the endpoint would affect all proxied users. Keep authorization mandatory even on loopback and enforce any per-source policy before proxying. No actual tunneled egress or live services tested.

### 2026-12-21 — 1.3 shared listener

After adding the required VPN mode to the fixture, [CI 76bebf9](https://github.com/ilyakaverin/tt_server/actions/runs/50910210476/job/157152679835) confirmed the Linux CLI connected signal, established sockets before and after the relay suite, and four successful HTTPS and WebSocket carrier tests. Loopback and echo backend only. No mobile clients, real Telegram, tunnel egress or live cutover tested.

### 2026-12-21 — 2.1 Ubuntu 24.04 prerequisites

Run 50910945945 failed on user namespace UID mapping. [Job 157155762085](https://github.com/ilyakaverin/tt_server/actions/runs/50911113331/job/157155762085) passed bootstrap, make check, Certbot 2.9.0, ShellCheck, 87 Python tests and all documented local shell tests including ten simulated installs. The workflow scopes the namespace exception to a temporary runner binary. Ubuntu 26.04 and Debian 13 were exercised with stubbed OS metadata only. No live install or firewall changes.

### 2026-12-21 — 2.2 staged Caddy installation

[Ubuntu job 157161473194](https://github.com/ilyakaverin/tt_server/actions/runs/50912785078/job/157161473194) passed ShellCheck, 87 Python tests, 10 standalone and 10 Caddy simulated installation cases, permissions, locks and ordering. Local syntax, make dry run and read-only comparison of systemd MainPID against TCP listeners passed. No endpoint staging, package changes or service operations on the VPS. Local endpoint configuration and activation remain pending.

### 2026-12-21 — 2.3 loopback staging

Initial failures exposed a merged prompt/status line and an unpacked directory with mode 0777. At 36dac11 the [Ubuntu job](https://github.com/ilyakaverin/tt_server/actions/runs/50916601633/job/157174515898) confirmed mode 0700 before account setup, real non-root read-only access, 93 Python tests and shell checks. The [L4 job](https://github.com/ilyakaverin/tt_server/actions/runs/50916601421/job/157174515477) passed with generated settings and synthetic certificates. Account access and client traffic were separate tests. No production service or filter activation.

### 2026-12-21 — 2.4 local reply filtering

At 25fd997 the [Ubuntu job](https://github.com/ilyakaverin/tt_server/actions/runs/50918553457/job/157181158881) passed 94 Python tests, isolated local TCP and UDP checks, unrelated table comparison, 24 egress cases per layout, guard rejection of empty sets, missing rules and missing table, and restoration. The separate [L4 job](https://github.com/ilyakaverin/tt_server/actions/runs/50918553441/job/157181158420) passed. No live systemd stop, external SSH, production firewall or real tunneled egress was tested.

### 2026-12-21 — 2.5 local health reporting

At c191c1c, [Ubuntu](https://github.com/ilyakaverin/tt_server/actions/runs/50919410787/job/157184058237) passed 100 Python tests and the shell and namespace checks. [L4](https://github.com/ilyakaverin/tt_server/actions/runs/50919410839/job/157184058294) verified the local endpoint listener, certificate, SNI and h2 through the temporary frontend with a test trust root. No public 443, Certbot renewal or live systemd failure action was tested.

### 2026-12-22 — 2.6 documentation review

Checked local Markdown links and section anchors across nine documents, Bash syntax in the [staging guide](INSTALL_CADDY.md), and Make dry runs for install-caddy, status and doctor. [ADR 0002](adr/0002-caddy-l4.md) records the design and remaining integration gaps. Documentation only. No installation, certificate issuance, service changes or additional runtime tests.

### 2026-12-22 — 3.1 Certbot webroot

At 0edcd1a the [ACME job](https://github.com/ilyakaverin/tt_server/actions/runs/51020995583/job/157520680329) passed local HTTP-01 on TCP 80 against Pebble, certificate hostname and webroot authenticator checks, challenge cleanup, and before/after relay HTTPS checks with the same Caddy PID and leaf fingerprint. The [Ubuntu job](https://github.com/ilyakaverin/tt_server/actions/runs/51020995443/job/157520680522) passed 104 Python tests and the existing shell and network checks. The relay was a synthetic site with Caddy internal TLS. Public issuance, uninterrupted traffic, key deployment and renewal remain unverified.

### 2026-12-22 — 3.2 certificate pair deployment

After correcting a single-GID fixture, all 110 Python tests passed locally. The [final ACME job](https://github.com/ilyakaverin/tt_server/actions/runs/51022733908/job/157526599955) passed 15 selected tests, two Pebble issuances, access checks under real user accounts, mismatched key rejection, rollback, retry and unchanged deployment. Directory exchange used the runner filesystem. Service state, stop, start and readiness were mocked. No live service recovery, scheduled renewal or power loss test.

### 2026-12-22 — 3.3 renewal continuity

The initial fixture hit its one-second WebSocket idle deadline. With a ten-second LongPoll period in the test server, [1b441ef](https://github.com/ilyakaverin/tt_server/actions/runs/51024545498/job/157532723193) passed 59 fresh HTTPS checks and 59 echoes on one WebSocket through automatic Caddy internal leaf rotation and forced Certbot renewal against Pebble. The changed VPN certificate and key matched the renewed lineage after the hook. Caddy kept its PID. The endpoint was mocked inactive. Scheduled renewal, live Telegram and production routing remain untested.

### 2026-12-22 — 4.1 reproducible Linux amd64 build

After moving caches outside the Go module, the [baseline](https://github.com/ilyakaverin/tt_server/actions/runs/51040043136/job/157585634618) and [pinned rebuild](https://github.com/ilyakaverin/tt_server/actions/runs/51042971583/job/157595523723) produced four matching Caddy v2.11.4 binaries with L4 v0.1.2 and Go 1.26.5. Each job compared two builds byte for byte. Across jobs all four digests in [the manifest](../config/caddy-l4.sha256) matched. Both jobs passed loopback TLS passthrough, h2 ALPN and unknown or missing SNI rejection. GitHub reported a 36,397,081-byte artifact for 71d32e7. This checks repeatability on Ubuntu 24.04 hosted runners with network access. Production configuration and deployment remain pending.

### 2026-12-22 — 4.2 shared listener candidate

[CI ed96ef8](https://github.com/ilyakaverin/tt_server/actions/runs/51187418452/job/158097464320) adapted the complete synthetic candidate with the pinned binary. Assertions covered hostname rejection, exact SNI matches, ordered close fallback, loopback destinations, PROXY v2 only for the relay, required PROXY before TLS, HTTP listener addresses, protocols and read timeouts. Separately, stock Caddy 2.11.4 adapted the HTTP portion and the existing relay file with synthetic environment values. Relay routes including headers, errors, protocols and both read timeouts matched. The independent loopback SNI smoke test used its own configuration. Full provisioning, address forwarding at runtime and rollback remain unverified.

### 2026-12-22 — 4.3 validation and return to stock

[CI 01f5b8d](https://github.com/ilyakaverin/tt_server/actions/runs/51189558493/job/158104812394) validated the unmodified rendered candidate with the pinned L4 binary. A standard Caddy build from the same dependency tree rejected it. In isolated network and PID namespaces the test used temporary leaf certificates, a synthetic HTTP relay and an OpenSSL TLS backend. Across stock, L4 and restored stock runs the HTTP backend observed 127.0.0.2 via X-Forwarded-For. The VPN hostname reached the separate TLS backend through TCP 443. Both restored SHA-256 checks passed, relay HTTPS recovered and TCP 8444 was absent. No live binary, public CA, Telegram, TrustTunnel authentication, systemd transition or timed rollback was exercised by this test.

### 2026-12-22 — 5.1 installer and regression checks

[Ubuntu 24.04 job at 9be5b1c](https://github.com/ilyakaverin/tt_server/actions/runs/51190632619/job/158108486537) passed bootstrap, make check, ShellCheck, 110 Python tests, endpoint archive checks, 11 standalone and 12 Caddy install simulations, permission and lock checks, and dedicated account staging. Static systemd verification included all five services and three timers with a substitute endpoint executable and fixture nftables unit. Network namespace tests passed activation, transaction rollback and pending recovery, 12 reply cases, loopback isolation and 24 egress cases per port (443 and 8443), including separate guard checks for both layouts. The installer used simulated dependencies and service state. Live systemd transitions, public connectivity and reboot remain outside this run.

### 2026-12-22 — 5.2 shared gateway

The first run rejected the documentation-range destination. The [passing job](https://github.com/ilyakaverin/tt_server/actions/runs/51191920778/job/158112902203) kept private-network blocking enabled and routed a single origin alias inside the isolated topology. The HTTP/2 probe checked valid, wrong and absent credentials (200, 407, 407). A separate client namespace reached 443 and received refusals on TCP 8080, 8443 and 8444. Linux client 1.3.0 used SOCKS through endpoint 1.3.1. The observer saw 198.51.100.1 for TCP, UDP echo and DNS over UDP. Two echoes on one relay WebSocket bracketed the VPN tests. The [renewal regression](https://github.com/ilyakaverin/tt_server/actions/runs/51191357447/job/158110955832) passed with 56 echoes. No public IP, OS resolver leak test, live Telegram, mobile client or production firewall was involved.

### 2026-12-23 — 5.3 firewall enforcement and timed stop

The initial workflow stopped on SC2034. The [corrected Ubuntu job](https://github.com/ilyakaverin/tt_server/actions/runs/51192914909/job/158116303058) passed 24 egress cases for the Caddy layout across three UIDs, IPv4/IPv6, TCP/UDP and allowed/blocked destinations. The local reply exception, UDP denial and unchanged unrelated table passed. The separate standalone reply suite passed 12 cases.

On the disposable VM the real systemd timer first verified the table. Removing it in the isolated namespace produced a watchdog failure and automatic endpoint stop after 30 seconds. TCP 8443 was gone. One relay WebSocket delivered 34 echoes including a post-stop check. Test unit copies used NetworkNamespacePath and a namespace-aware startup gate. This demonstrates delayed shutdown, with no guarantee of filtering during the gap. There was no live Telegram, production VPS, reboot or packet-loss measurement.

### 2026-12-23 — 5.4 lifecycle and idle measurements

The first boot attempt timed out after the baseline HTTPS response. The [successful job at 1394667](https://github.com/ilyakaverin/tt_server/actions/runs/51198584291/job/158135564613) used journal output and disabled the serial login prompt. QEMU/KVM ran Ubuntu 24.04 with two vCPUs, 2 GiB and no NIC. The guest used a local HTTP responder in place of Telegram and synthetic TLS leaves. Each gateway check covered relay HTTPS, endpoint listener identity, firewall verification, VPN leaf and h2 on TCP 443, and an active watchdog timer.

| Test | Result | Scope |
| --- | --- | --- |
| Renewal | [Separate ACME run](https://github.com/ilyakaverin/tt_server/actions/runs/51191357447/job/158110955832) passed forced Certbot renewal and Caddy internal rotation during 56 echoes. The VM deployed a second synthetic pair to an active endpoint and verified the served leaf. | No public CA, scheduled Certbot run or established VPN session continuity test. |
| Caddy restart | Both routes and filter checks recovered. | Fresh connections only. |
| Endpoint restart | Both routes and filter checks recovered. | No reconnection timing. |
| Guest reboot | Boot ID changed. Both routes, persistent filter restoration and timer checks passed. | One guest reboot with no external network. |
| Operational rollback | Stopped and disabled VPN and watchdog timer. Restored stock binary and Caddyfile, matched hashes, validated and recovered relay HTTPS. Removed the test filter and verified no TCP listeners on 8443 or 8444. | Staged files and account left intact. No timed rollback, SSH recovery or VPS changes. |

Idle samples used 10 seconds of per-service cgroup CPU time as a percentage of one vCPU and a final main-process proportional set size (PSS). No synthetic load. These are individual observations, not capacity estimates.

| Process | PSS KiB | CPU % |
| --- | ---: | ---: |
| Stock Caddy | 49324 | 0.018 |
| Caddy L4 | 49856 | 0.020 |
| TrustTunnel | 11028 | 0.000 |

The shared configuration added 11560 KiB (11.29 MiB) across these main processes. The measured CPU delta was 0.002 percentage points. Rounding and short sampling limit interpretation. Background jobs, production traffic, real lists and the Telegram backend are outside the comparison.

### 2026-12-23 — 6.1 preflight

The owner authorized preparation. All five relevant services were active. The root-only local backup matched 29 source files and the running Caddy executable. Four network exports passed their stored digest checks. No firewall restore was attempted. The owner reported a second session. Server checks identified one authenticated SSH login and one SSH transport. Agent access is separate. No live switch.

### 2026-12-23 — 6.1 timed rehearsal

A transient systemd timer drove the recovery script against disposable copies. Approved hashes restored both files, unknown edits were rejected, service actions were simulated and the unchanged live pair took the no-op path. A separate one-hour live timer was armed with no candidate changes registered. Invocation identifiers for SSH, Caddy and both proxies stayed unchanged. Before mutation verify the timer, register reviewed candidates, cover any new service state and confirm the independent SSH path. No automated full firewall replay or reboot persistence.

### 2026-12-23 — 6.1 DNS preflight

The selected VPN hostname differs from the active relay hostname and passed the installer network check. Three resolvers returned one matching IPv4 address each and no IPv6 records. The owner reconfirmed console access. Only one SSH transport was observed. No certificate request or service change.

### 2026-12-23 — 6.2

Staging passed, including profile validation, restricted ownership, active services and unchanged invocation IDs. The owner accepted a possible brief relay reconnect for HTTP-01 and authorized Certbot registration. One SSH transport observed.

### 2026-12-23 — 6.2

Caddy reloaded via SIGUSR1 with unchanged PID, relay leaf and HTTP 200. Webroot issuance and restricted pair deployment passed. Renewal hook installed and Certbot timer active. No L4 cutover.

### 2026-12-23 — 6.2

Initial lists passed a separate network namespace load. The live UID filter preserved stateless IPv4, IPv6 and relay rules. The endpoint listened only on IPv4 loopback. The served leaf, h2, authenticated check (200), incorrect and missing credentials (407 each) passed. Three timer checks succeeded. No public VPN listener or endpoint boot enablement. The existing recovery timer remains armed.

### 2026-12-23 — 6.3

Production candidate and downloaded build matched the reviewed checksums. Validation under the service account and comparison with current relay routes passed. Recovery rehearsal restored both fixture files.

### 2026-12-23 — 6.3

Owner approved cutover and confirmed Telegram through the proxy afterwards. Immediate and repeated HTTPS checks returned 200 with the prior leaf. Shared listener passed local h2, VPN leaf, positive and negative authentication, webroot and unmatched SNI checks. Unrelated network rules and SSH and proxy invocations matched. Off-host VPN and persistence pending.

### 2026-12-23 — 6.4 import preparation

The native export settings matched the expected credentials, server hostname, IPv4 endpoint, HTTP/2 and TLS verification. A single URI was extracted from multiline output into a root-only file outside the repository. Off-host import remains pending.

### 2026-12-23 — 6.4 live acceptance

The owner confirmed working VPN from the client after import and previously confirmed Telegram. Both paths had active connections. SSH and relay invocation IDs and the original stateless firewall rules matched. All 17 doctor probes passed. Boot enablement and the four scheduled tasks were verified. The recovery timer was stopped after acceptance and verified inactive. The next watchdog run succeeded. A live sample showed approximately 16 MiB for Caddy and 9.5 MiB for the endpoint in systemd MemoryCurrent, with no automatic restarts. Two SSH transports were briefly observed but only one authenticated login was confirmed. No production reboot, DNS leak measurement, load test or scheduled public renewal was performed.

### 2026-12-23 — main integration

Parsed the four workflow files and compared both event filters with each previous path list. Push and pull request events now target main. Workflow permissions remain read-only. Check the pull request and resulting main commit for the respective run conclusions.

### README-1 · 2026-12-23

Cross-checked the standalone and Caddy steps against bootstrap.sh, scripts/install.sh, the Makefile and the network and forwarding validators. Verified relative links and anchors, parsed 11 shell blocks with bash -n and checked 14 referenced Make targets with make -n. No installation or service operation was performed.

### Single standalone issuer · 2026-12-23

At 8f754b0 the [Ubuntu job](https://github.com/ilyakaverin/tt_server/actions/runs/51353888841/job/158656261923) passed ShellCheck, 111 Python tests and namespace installation scenarios. The success fixture requires exactly one Certbot call including a refused reinstall. A separate smoke test used the official 1.3.1 executable, the dedicated service account and a private certificate in a temporary Certbot layout. Initial publication, TCP and UDP listeners and an h2 handshake with hostname verification passed. The first fixture isolated PID 1 too early and lost systemd connectivity. Only the endpoint launch now uses a separate PID namespace.

The [HTTP-01 fixture](https://github.com/ilyakaverin/tt_server/actions/runs/51353888878/job/158656261757) and [Caddy L4 checks](https://github.com/ilyakaverin/tt_server/actions/runs/51353888854/job/158656261235) also passed. No public ACME issuance or complete fresh VPS deployment was attempted.

## 2026-12-23 · Ubuntu 24.04 systemd acceptance (#7, #20, #28)

[Offline guest](https://github.com/ilyakaverin/tt_server/actions/runs/51405683062/job/158836345045) at 3ca28e8 used the installed project unit, pinned endpoint 1.3.1, a test certificate and synthetic feed snapshot. The first image build failed resolving Certbot dependencies with debootstrap. Installing Certbot through APT after base setup fixed the fixture.

- #7. The endpoint reached inactive at 8.866208 s. The flushing nftables restart ran between 8.876132 and 8.889898 s. Endpoint activation began at 8.894103 s. Both invocations changed, the table handle changed from 6 to 8, and stable doctor checks passed on both sides. A separate stop propagated to TrustTunnel. Starting nftables alone left the endpoint inactive until explicit recovery. Reload and direct ruleset edits remain outside systemd ordering.
- #20. Verified the installed unit, UID, isolated mount namespace, no-new-privileges, seccomp and capability bounds. The endpoint used 12 descriptors with one HTTP/2 TLS session, soft limit 65536 and hard limit 524288. No new load test was run. See earlier 128-connection observations for separate non-systemd measurements. The [real DynamicUser worker](https://github.com/ilyakaverin/tt_server/actions/runs/51405683062/job/158836345485) on another disposable runner prepared 13728 IPv4 and 9920 IPv6 prefixes without activating them.
- #28. Three restarts with the real timer enabled completed without a stop job. Deliberate table loss caused the watchdog to invoke the stop service. Explicit restart restored filtering and doctor passed. These observations supplement the simulated invocation-change tests. They do not prove every race interleaving or eliminate the window between the final state read and shutdown.

The [Caddy build and lifecycle job](https://github.com/ilyakaverin/tt_server/actions/runs/51405683062/job/158836345470) passed and produced the caddy-l4-linux-amd64 artifact. No production service or firewall operations.

## 2026-12-27 · Watchdog timeout recovery

A five-second systemctl show timeout triggered the failure handler. The subsequent filter check passed. A managed start restored local h2 and DNS checks and two scheduled watchdog checks passed. No external client verification. Tests cover transient lookup failure, retry exhaustion, unchanged filter failure and deadline expiry.

At 09c802b all 115 local tests and [Ubuntu](https://github.com/ilyakaverin/tt_server/actions/runs/52031625530), [Caddy routing](https://github.com/ilyakaverin/tt_server/actions/runs/52031625560) and [offline VM checks](https://github.com/ilyakaverin/tt_server/actions/runs/52031625471) passed. Deployed both Python modules after backing up and comparing the installed originals. Direct guard, doctor, VPN UID DNS and three scheduled guard checks passed with unchanged service invocations. No external client session observed. Timeouts were simulated in tests only.
