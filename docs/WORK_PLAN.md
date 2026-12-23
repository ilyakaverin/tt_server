# Work plan for the next implementation agent

Current priority — [Caddy L4 integration](CADDY_L4_PLAN.md) · [Progress](PROGRESS.md). Keep the clean-host work below pending separate approval.

Prepared on 2026-12-14 from the [re-audit](REVIEW.md#re-audit-after-remediation-main-at-ae42a6c) of main at ae42a6c. Read [AGENTS.md](../AGENTS.md) first. It overrides this plan.

## Ground rules

- Work on one issue at a time, in the order below. Reference the issue in every commit.
- Never touch the production VPS. Phase 2 uses disposable VMs and starts only after the owner explicitly approves it.
- Keep fail-closed behavior. Preserve SSH and unrelated firewall rules. Never flush the ruleset.
- Keep secrets, live identifiers (addresses, hostnames, credentials) and downloaded IP lists out of commits, docs and issue comments.
- Record in docs/REVIEW.md what actually ran and what did not. Never report a test that was not run.
- Close an issue only when its acceptance criteria pass. Otherwise, comment on what remains.

A code change is done when all of the following hold:
- `python3 -B -m unittest discover -s tests` passes.
- The local shell checks in [tests/README.md](../tests/README.md) pass.
- `shellcheck` passes on every changed shell script.
- `systemd-analyze verify` passes for changed units.
- README, SECURITY, ARCHITECTURE and the directory guides describe the new behavior.
- docs/REVIEW.md has an entry for the change.

## Phase 1: local fixes (no VM)

### 1.1 #28: watchdog stops a freshly restarted endpoint

The watchdog passes `ExecCondition` and then runs `check_identity()` and the table guard. A restart in between fails the check, and `OnFailure` stops the new instance. Examples are a certificate deploy, `make restart`, `make website`, an nftables restart or a crash restart. During a stop, `ControlGroup` is empty. During start-pre, `MainPID=0`. The cgroup can also vanish between reads.

- In lib/firewall_watch.py, read `InvocationID` and `ActiveState` of trusttunnel.service before the checks.
- If a check raises, read both again:
  - Same invocation and still `active`: fail as today. This keeps the stop.
  - Invocation changed or unit not `active`: print a skip line and exit 0. The new instance passed its own `ExecStartPre` gate, and the next timer run checks it.
  - Properties unreadable: fail closed.
- Do not change `OnFailure`, tt-firewall-stop.service or the checks themselves. Doctor stays read-only.
- Tests: reuse the stub pattern from tests/test_endpoint_identity.py.
  - Exit 0 and no stop for: inactive, start-pre, changed invocation and a cgroup removed between reads.
  - Failure for: the same invocation with a UID mismatch, the same invocation with a table mismatch, and unreadable properties.
- Update the watchdog description in systemd/README.md and docs/ARCHITECTURE.md.
- Keep #28 open until the VM restart loop in Phase 2 passes.

### 1.2 shellcheck parse error in scripts/endpoint-user.sh

`[ ! "$2" "$1" ]` works at runtime, but shellcheck cannot parse it, so the rest of the file is not linted.

- Pass the expected type explicitly, for example with a `case` on `dir` or `file`, and keep the behavior identical.
- Run `shellcheck -x bootstrap.sh scripts/*.sh tests/*.sh`. List it in tests/README.md as an optional development check, not a runtime dependency.
- `unshare -Ur bash tests/endpoint_user.sh` must still pass.

## Phase 2: clean-host acceptance (#5, completing #7, #20 and #28)

Start only after the owner approves.

Prerequisites:
- Two disposable x86_64 VMs, one Debian 13 and one Ubuntu 26.04 LTS.
- Public IPv4 on each, plus IPv6 where the provider offers it.
- Console access and an independent recovery path.
- A separate test hostname per VM, with its A record pointing to that VM.
- Inbound TCP 80 and TCP/UDP 443.

Mind the Let's Encrypt budget. Each attempt can issue two certificates, one from the wizard and one from Certbot. Do not retry blindly. Follow [docs/INSTALL_RECOVERY.md](INSTALL_RECOVERY.md).

Run on each VM in this order and record results per OS:

1. Before installing, list vendor drop-ins on the stock image: `ls /usr/lib/systemd/system/service.d /etc/systemd/system/service.d /run/systemd/system/service.d`. check_identity rejects any drop-in on trusttunnel.service.
2. Install following README: `git clone`, `sh bootstrap.sh`, `make install` with the real wizard.
   - Expect `INSTALL OK` and `DOCTOR OK`.
   - Note whether the wizard issued its own certificate.
3. Check identity and permissions:
   - /opt/trusttunnel is `root:trusttunnel 0750`.
   - All endpoint processes run as the trusttunnel UID.
   - Record the output of `systemd-analyze security trusttunnel.service`.
4. Check filtering:
   - Run `bash tests/firewall_egress.sh` and `bash tests/firewall_replies.sh`.
   - With a real client over TCP and QUIC: listed IPv4 and IPv6 destinations are dropped and others pass.
   - Optionally run `make website` and check public HTTPS.
5. #20: run `python3 -B -m tests.runtime_hardening` at idle and `python3 -B -m tests.runtime_hardening --seconds 60 --feeds` under client load. Record the descriptor range and limits.
6. #7: use a flushing nftables configuration and follow the observer procedure in tests/README.md (`python3 -B tests/nftables_restart.py`).
7. #28, after Phase 1.1: restart trusttunnel.service at random intervals for about 30 minutes while the watchdog timer runs.
   - The endpoint must never be left stopped, and tt-firewall-stop.service must not run.
   - Then confirm a real failure still stops the endpoint: `nft delete table inet tt_filter` should stop it within about 31 s.
   - `make start` must restore it.
8. Certificates:
   - Run `certbot renew --dry-run --run-deploy-hooks`.
   - `systemctl start tt-cert-reconcile.service` must report `CERTIFICATE UNCHANGED`.
9. Lists and backups:
   - `make update`, then `make doctor`, which shows list freshness.
   - Run `make backup` eight times. Seven archives must remain.
10. Reboot:
    - tt_filter is restored before the endpoint starts.
    - All units are active, SSH is reachable and `make doctor` passes.
11. Record the results in docs/REVIEW.md without identifiers.
    - Close #5, #7, #20 and #28 only if their criteria pass.
    - Open a new issue for each failure.

## Phase 3: owner decisions (ask, do not decide)

- #16: keep it as a documented limitation or close it as not planned. Any fix needs positive-reply and negative-egress tests with the pinned binary.
- Tagging and publishing v0.1.0-alpha after Phase 2. Create no tag or release without approval.
- Moving the existing production installation to the new revision (see "Updating an existing checkout" in README). This is a separate operation that the owner must approve.

## Phase 4: backlog, in priority order

1. #22 alerting. Every fail-closed stop is currently silent, including the watchdog and #28.
   - Add a `tt-notify@.service` template. It runs an operator-configured command from /etc/tt-server, such as local mail. Without that configuration it logs to the journal only.
   - Attach it with `OnFailure=` to tt-firewall-watch.service, tt-update.service and tt-cert-reconcile.service.
   - Consider a daily doctor timer for certificate and list age.
   - No telemetry and no external services by default.
2. #21: event-driven detection with an `nft monitor` listener (stdlib plus subprocess), and re-applying the table after an nftables reload. Reuse the invocation check from #28.
3. #24:
   - First record `git rev-parse HEAD` in each backup. This is a small change.
   - Then build restore: archive validation, the tarfile `data` filter, explicit confirmation, a pre-restore backup, service coordination and rollback tests.
4. #23: endpoint upgrade.
   - Use pinned checksums and verify the detached `.sig`.
   - Back up the binary, keep the configuration and certificates, and run a health check with rollback.
   - Never install the upstream service template.

Stop after each phase and summarize it for owner review before starting a phase that needs approval.
