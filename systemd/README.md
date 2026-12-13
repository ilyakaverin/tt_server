# Service and timer units

The fresh installer copies the project units into /etc/systemd/system. Editing the checkout alone does not replace installed units. Scripts and Python modules run from /opt/tt-server, so changes there can affect the next invocation.

| Unit | Behavior |
| --- | --- |
| trusttunnel.service | Restores and checks the firewall in a privileged startup step, then runs the endpoint as trusttunnel. Follows nftables stop and restart through PartOf and After. |
| tt-firewall-watch.timer | Schedules a check after activation and about 30 seconds after each check finishes. |
| tt-firewall-watch.service | Checks an active endpoint's identity and live filter with a 15-second timeout. Failure triggers tt-firewall-stop.service. |
| tt-firewall-stop.service | Requests an explicit stop of trusttunnel.service. Recovery requires starting the endpoint again. |
| tt-update.timer and .service | Refresh lists daily at 04:00 UTC plus up to 30 minutes of random delay. The timer is persistent. |
| tt-cert-reconcile.timer and .service | Retry certificate deployment at 02:00 and 14:00 UTC. The timer is persistent. |

The distribution's certbot.timer handles renewal. The reconciliation job deploys an existing certificate. The project watchdog reacts after detecting a failure and cannot guarantee continuous isolation. Read the [maintenance instructions](../README.md) before changing nftables or the endpoint unit.
