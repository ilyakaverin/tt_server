# Service and timer units

The fresh installer copies the project units into /etc/systemd/system. Editing the checkout alone does not replace installed units. Scripts and Python modules run from /opt/tt-server, so changes there can affect the next invocation.

| Unit | Behavior |
| --- | --- |
| trusttunnel.service | Restores and checks the firewall in a privileged startup step, then runs the endpoint as trusttunnel. Follows nftables stop and restart through PartOf and After. |
| tt-firewall-watch.timer | Schedules a check after activation and about 30 seconds after each check finishes. |
| tt-firewall-watch.service | Checks an active endpoint's identity and live filter with a 15-second timeout. Skips non-active units and discards failures if the invocation changed or left active state. A failure on the same active invocation, unreadable properties or a timeout triggers tt-firewall-stop.service. |
| tt-firewall-stop.service | Requests an explicit stop of trusttunnel.service. Recovery requires starting the endpoint again. |
| tt-update.timer and .service | Refresh lists daily at 04:00 UTC plus up to 30 minutes of random delay. The timer is persistent. |
| tt-cert-reconcile.timer and .service | Retry certificate deployment at 02:00 and 14:00 UTC. The timer is persistent. |

The distribution's certbot.timer handles renewal. The reconciliation job deploys an existing certificate. The project watchdog reacts after detecting a failure and cannot guarantee continuous isolation. Read the [maintenance instructions](../README.md) before changing nftables or the endpoint unit.

## Restart and stop limits

The endpoint unit sets StartLimitIntervalSec=60s and StartLimitBurst=5. This bounds rapid failures of the privileged startup check or the endpoint itself. Failures spaced far enough apart can still retry indefinitely. An explicit watchdog stop suppresses Restart=on-failure.

TimeoutStopSec=10s belongs to trusttunnel.service because that unit owns the endpoint processes. The stop helper only requests the stop. The default control-group signal sequence allows SIGTERM first, followed by SIGKILL if needed. See [recovery steps](../README.md#recovering-from-a-restart-loop).

## Target-host verification for #20

On a disposable supported VM, run a fresh install and confirm the privileged startup check succeeds. Review `systemd-analyze security trusttunnel.service`, then run `make update` and `make doctor`. Confirm that the temporary downloader runs without root, a failed download retains the previous lists and the endpoint can still serve TCP, QUIC and DNS. Check the service's actual descriptor use during representative traffic.

```sh
pid=$(systemctl show -p MainPID --value trusttunnel.service)
test "$pid" -gt 0 && grep 'Max open files' "/proc/$pid/limits"
test "$pid" -gt 0 && ls -1 "/proc/$pid/fd" | wc -l
```

The pinned [endpoint startup code](https://github.com/TrustTunnel/TrustTunnel/blob/113cdc89559b9d2698e1477b3d0af89e95c0b7cf/endpoint/src/main.rs) attempts to raise the soft limit to the lower of the hard limit and 65,536. The unit leaves the host hard limit unchanged.

For port 8443 the existing firewall watchdog also checks the local profile and credentials policy. Failures use the same invocation recheck and endpoint-only stop action. It never connects to Caddy. SNI and TLS checks run on demand through status and doctor.
