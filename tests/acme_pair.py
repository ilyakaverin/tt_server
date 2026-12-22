"""Run only inside the ACME fixture with a test CA, no service manager."""
import grp
import os
from pathlib import Path
import subprocess
from unittest.mock import call, patch

from lib import cert_pair
from lib.cert_deploy import verify_pair


def exercise(issue):
    root = Path.cwd() / "endpoint"
    root.mkdir(mode=0o755)
    current = root / "certs"
    current.mkdir()
    os.chown(current, 0, grp.getgrnam("trusttunnel").gr_gid)
    current.chmod(0o750)
    backups = Path.cwd() / "backups"
    backups.mkdir(mode=0o700)
    lineage = Path("/etc/letsencrypt/live/vpn.test")

    def publish():
        cert_pair.publish(root, lineage, verify_pair, backups)

    def pair():
        return tuple((current / name).read_bytes() for name in cert_pair.NAMES)

    def access(user, flag, path):
        return subprocess.run(["runuser", "-u", user, "--", "test", flag, str(path)],
                              check=False).returncode == 0

    with patch.object(cert_pair, "service_active", return_value=False) as active, \
            patch.object(cert_pair, "action") as action, patch.object(cert_pair, "wait_ready") as ready:
        publish()
        action.assert_not_called()
        old = pair()
        for name in cert_pair.NAMES:
            assert access("trusttunnel", "-r", current / name)
            assert not access("trusttunnel", "-w", current / name)
            assert not access("nobody", "-r", current / name)
        assert not access("trusttunnel", "-r", lineage / "privkey.pem")
        assert not access("trusttunnel", "-x", Path.cwd() / "state")
        issue()
        new = tuple((lineage / n).read_bytes() for n in ("fullchain.pem", "privkey.pem"))
        assert new[0] != old[0] and new[1] != old[1]
        try:
            verify_pair("vpn.test", lineage / "fullchain.pem", current / "key.pem")
        except ValueError as exc:
            assert str(exc) == "certificate/key mismatch"
        else:
            raise AssertionError("mismatched pair accepted")
        active.return_value = True
        ready.side_effect = [RuntimeError("test readiness failure"), None]
        try:
            publish()
        except RuntimeError as exc:
            assert str(exc) == "test readiness failure"
        else:
            raise AssertionError("expected simulated readiness failure")
        assert pair() == old
        assert action.call_args_list == [call("stop"), call("start")] * 2
        ready.side_effect = None
        publish()
        assert pair() == new
        action.reset_mock()
        publish()
        action.assert_not_called()
        assert not access("trusttunnel", "-x", backups)
    print("PASS: real certificate pair, restricted access, mismatch, rollback and retry")
