from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lib.active_snapshot import active, commit_pointer
from lib.firewall_update import tracked_refresh
from lib.nft_transaction import update
from lib.update_state import check_refresh, record
from tests.snapshot_fixture import stage


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Path(tmp.name)
        self.pointer = self.store / "active"
        self.pointer.write_text("a" * 64 + "\n")
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))

    def test_age_and_unchanged_refresh(self):
        os.utime(self.pointer, (1, 1))
        with self.assertRaisesRegex(ValueError, "age"):
            check_refresh(self.store, 72)
        with patch("lib.firewall_update.refresh", return_value=self.store / ("a" * 64)):
            tracked_refresh(self.store, False)
        check_refresh(self.store, 72)
        self.assertEqual(self.pointer.stat().st_mtime, 1)
        with patch("time.time", return_value=20000):
            record(self.store, "success", False, "a" * 64)
        with patch("time.time", return_value=23601):
            check_refresh(self.store, 2)
            with self.assertRaisesRegex(ValueError, "age"):
                check_refresh(self.store, 1)
        self.pointer.write_text("b" * 64 + "\n")
        with self.assertRaisesRegex(ValueError, "match"):
            check_refresh(self.store, 72)

    def test_failure_does_not_refresh(self):
        check_refresh(self.store, 72)
        with patch("lib.firewall_update.refresh", side_effect=ValueError("rejected")):
            with self.assertRaisesRegex(ValueError, "rejected"):
                tracked_refresh(self.store, False)
        with self.assertRaisesRegex(ValueError, "failed"):
            check_refresh(self.store, 72)
        self.assertEqual(self.pointer.read_text(), "a" * 64 + "\n")

    def test_override_logged(self):
        with patch("lib.firewall_update.refresh", return_value=self.store / ("a" * 64)) as refresh, \
                patch("syslog.syslog") as log, patch("syslog.openlog"):
            tracked_refresh(self.store, True)
            refresh.assert_called_once_with(self.store, True)
            log.assert_called_once()
        self.assertTrue(json.loads((self.store / "update.json").read_text())["forced"])
        check_refresh(self.store, 72)

    def test_large_change_needs_explicit_override_and_integrity(self):
        root = self.store
        (root / "ipv6.txt").write_text("2001:db8::/32\n")
        (root / "ipv4.txt").write_text("192.0.2.0/24\n")
        old = stage(root, root)
        commit_pointer(root, old.name)
        (root / "ipv4.txt").write_text("198.51.100.0/24\n")
        new = stage(root, root)
        applied = []
        with self.assertRaisesRegex(ValueError, "coverage"):
            update(root, new.name, applied.append)
        self.assertFalse(applied)
        update(root, new.name, applied.append, force=True)
        self.assertEqual(active(root), new)
        self.assertEqual(applied, [new])
        (old / "ipv4.txt").write_text("corrupt")
        with self.assertRaisesRegex(ValueError, "checksum"):
            update(root, old.name, applied.append, force=True)
        self.assertEqual(active(root), new)

    def test_force_still_checks_absolute_limits_and_host_overlap(self):
        from lib import firewall_update
        import ipaddress
        import shutil

        root = self.store
        store = root / "store"
        (root / "ipv4.txt").write_text("192.0.2.0/24\n")
        (root / "ipv6.txt").write_text("2001:db8::/32\n")
        old = stage(root, store)
        commit_pointer(store, old.name)
        config = root / "firewall.json"
        config.write_text('{"interface":"eth0","addresses":["192.0.2.1"],"port":443}')
        for version, base, stride, prefix in [(4, "32.0.0.0", 15, 18), (6, "2600::", 97, 32)]:
            start = ipaddress.ip_address(base)
            (root / f"ipv{version}.txt").write_text("".join(
                f"{start + (i << stride)}/{prefix}\n" for i in range(2048)))

        def fetch(command, check):
            dest = Path(command[-1])
            dest.mkdir()
            for name in ("ipv4.txt", "ipv6.txt"):
                shutil.copyfile(root / name, dest / name)

        applied = []
        temp = tempfile.TemporaryDirectory
        self.enterContext(patch.object(firewall_update, "Path", side_effect=lambda p:
                               config if str(p).endswith("firewall.json") else Path(p)))
        self.enterContext(patch("tempfile.TemporaryDirectory", side_effect=lambda **kw: temp(dir=root)))
        self.enterContext(patch("subprocess.run", side_effect=fetch))
        self.enterContext(patch("subprocess.check_output", return_value=b"991"))
        self.enterContext(patch.object(firewall_update, "check"))
        addresses = self.enterContext(patch("lib.snapshots.host_addresses", return_value=set()))
        self.enterContext(patch.object(firewall_update, "update", side_effect=lambda s, name, force:
                                  update(s, name, applied.append, force=force)))
        with self.assertRaisesRegex(ValueError, "coverage"):
            firewall_update.refresh(store, False)
        addresses.return_value = {ipaddress.ip_address("32.0.0.1")}
        with self.assertRaisesRegex(ValueError, "overlap"):
            firewall_update.refresh(store, True)
        addresses.return_value = set()
        self.assertEqual(active(store), old)
        accepted = firewall_update.refresh(store, True)
        self.assertEqual(applied, [accepted])
        (root / "ipv4.txt").write_text("32.0.0.0/18\n")
        with self.assertRaisesRegex(ValueError, "prefix count"):
            firewall_update.refresh(store, True)
        self.assertEqual(active(store), accepted)

    @patch("subprocess.run")
    @patch("subprocess.check_output")
    def test_timer_requires_persistent_enablement_and_activity(self, enabled, run):
        from lib.doctor import check_timer
        from subprocess import CalledProcessError
        enabled.return_value = "enabled-runtime\n"
        with self.assertRaises(ValueError):
            check_timer("tt-update.timer")
        enabled.return_value = "enabled\n"
        check_timer("tt-update.timer")
        run.assert_called_once_with(["systemctl", "is-active", "--quiet", "tt-update.timer"], check=True)
        run.side_effect = CalledProcessError(3, "systemctl")
        with self.assertRaises(CalledProcessError):
            check_timer("certbot.timer")
