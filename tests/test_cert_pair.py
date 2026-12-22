"""Filesystem tests on temporary directories, without live service operations."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, call

from lib import cert_pair


class PairTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.root = base / "endpoint"
        self.root.mkdir(mode=0o700)
        self.dest = self.root / "certs"
        self.dest.mkdir()
        self.gid = os.getegid()
        os.chown(self.dest, os.geteuid(), self.gid)
        self.dest.chmod(0o750)
        self.backups = base / "backups"
        self.backups.mkdir(mode=0o700)
        self.lineage = base / "live/vpn.test"
        self.archive = base / "archive/vpn.test"
        self.lineage.mkdir(parents=True)
        self.archive.mkdir(parents=True)
        for stem in ("fullchain", "privkey"):
            entry = self.archive / (stem + "1.pem")
            entry.write_text(stem)
            entry.chmod(0o600)
            (self.lineage / (stem + ".pem")).symlink_to(entry)
        # Single-ID user namespaces have no second mapped GID. The ACME job
        # exercises the real trusttunnel group and cross-account permissions.
        self.enterContext(patch.object(cert_pair, "service_gid", return_value=self.gid))
        self.active = self.enterContext(patch.object(cert_pair, "service_active", return_value=False))
        self.action = self.enterContext(patch.object(cert_pair, "action"))
        self.ready = self.enterContext(patch.object(cert_pair, "wait_ready"))
        self.verify = self.enterContext(patch("lib.cert_deploy.verify_pair"))

    def publish(self):
        cert_pair.publish(self.root, self.lineage, self.verify, self.backups)

    def test_initial_and_unchanged(self):
        self.publish()
        for name in cert_pair.NAMES:
            info = (self.dest / name).stat()
            self.assertEqual(info.st_mode & 0o777, 0o640)
            self.assertEqual(info.st_gid, self.gid)
        self.active.return_value = True
        self.publish()
        self.action.assert_not_called()
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_restart_failure_restores_both(self):
        self.publish()
        self.active.return_value = True
        for entry in self.archive.iterdir():
            entry.write_text("changed")
        self.ready.side_effect = [ValueError("not ready"), None]
        with self.assertRaisesRegex(ValueError, "not ready"):
            self.publish()
        self.assertEqual(self.action.call_args_list, [call("stop"), call("start")] * 2)
        self.assertEqual(self.ready.call_count, 2)
        backup, = self.backups.iterdir()
        for name, old in zip(cert_pair.NAMES, ("fullchain", "privkey")):
            self.assertEqual((self.dest / name).read_text(), old)
            self.assertEqual((backup / name).read_text(), old)
            self.assertEqual((backup / name).stat().st_mode & 0o777, 0o600)

    def test_exchange_failure_preserves_pair(self):
        self.publish()
        self.active.return_value = True
        (self.archive / "privkey1.pem").write_text("different")
        with patch.object(cert_pair, "exchange", side_effect=OSError("unsupported")):
            with self.assertRaises(OSError):
                self.publish()
        self.assertEqual((self.dest / "key.pem").read_text(), "privkey")
        self.assertEqual(self.action.call_args_list, [call("stop"), call("start")])

    def test_refuse_partial_and_foreign_paths(self):
        key = self.dest / "key.pem"
        key.write_text("only")
        with self.assertRaises(ValueError):
            self.publish()
        key.unlink()
        source = self.lineage / "privkey.pem"
        source.unlink()
        source.symlink_to(self.archive / "fullchain1.pem")
        with self.assertRaises(ValueError):
            self.publish()
        self.action.assert_not_called()
        self.assertFalse(any(self.dest.iterdir()))

    def test_validation_failure_never_stops_service(self):
        self.publish()
        self.active.return_value = True
        self.verify.side_effect = ValueError("mismatch")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.publish()
        self.action.assert_not_called()


class DedicatedGroupTests(unittest.TestCase):
    def test_reject_root_group(self):
        with patch.object(cert_pair.grp, "getgrnam", return_value=SimpleNamespace(gr_gid=0)):
            with self.assertRaisesRegex(ValueError, "dedicated"):
                cert_pair.service_gid()
