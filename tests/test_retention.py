import fcntl
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lib import retention
from lib.active_snapshot import active, commit_pointer
from tests.snapshot_fixture import stage


class RetentionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.policy = dict(extra_snapshots=2, stage_grace_hours=24,
                           certificate_grace_days=7, backup_count=2)

    def snapshots(self):
        self.store = self.root / "lists"
        (self.root / "ipv6.txt").write_text("2001:db8::/32\n")
        items = []
        for i in range(6):
            (self.root / "ipv4.txt").write_text(f"192.0.2.{i}/32\n")
            path = stage(self.root, self.store)
            os.utime(path, (i, i))
            items.append(path)
        commit_pointer(self.store, items[1].name)
        commit_pointer(self.store, items[0].name)
        return items

    def test_preserve_old_reactivated_pair_and_recent_snapshots(self):
        items = self.snapshots()
        commit_pointer(self.store, items[0].name)
        self.assertEqual(retention.snapshots(self.store, self.policy), 2)
        self.assertEqual([p.exists() for p in items], [True, True, False, False, True, True])
        self.assertEqual(active(self.store), items[0])
        self.assertEqual((self.store / "previous").read_text().strip(), items[1].name)
        self.assertEqual(retention.snapshots(self.store, self.policy), 0)

    def test_incomplete_state_never_pruned(self):
        items = self.snapshots()
        pending = self.store / "pending"
        pending.write_text(items[2].name + "\n")
        self.assertEqual(retention.snapshots(self.store, self.policy), 0)
        pending.unlink()
        (self.store / "previous").unlink()
        self.assertEqual(retention.snapshots(self.store, self.policy), 0)
        (self.store / "previous").write_text("invalid\n")
        with self.assertRaises(ValueError):
            retention.snapshots(self.store, self.policy)
        self.assertTrue(all(p.exists() for p in items))

    def test_skip_busy_lock(self):
        items = self.snapshots()
        with (self.store / ".lock").open() as reader:
            fcntl.flock(reader, fcntl.LOCK_SH)
            with self.assertRaises(BlockingIOError):
                retention.snapshots(self.store, self.policy)
        self.assertTrue(all(p.exists() for p in items))

    def test_stage_grace_and_unrecognized_content(self):
        self.snapshots()
        for i in range(4):
            path = self.store / f".stage-{i:08d}"
            (path / "snapshot").mkdir(parents=True)
            (path / "snapshot/ipv4.txt").touch()
            if i == 2:
                (path / "snapshot/unknown").touch()
            if i == 3:
                (path / "snapshot/ipv6.txt").symlink_to(self.root / "ipv6.txt")
            if i != 1:
                os.utime(path, (1, 1))
        retention.snapshots(self.store, self.policy)
        self.assertFalse((self.store / ".stage-00000000").exists())
        self.assertEqual(len(list(self.store.glob(".stage-*"))), 3)
        self.assertTrue((self.root / "ipv6.txt").exists())

    def test_certificates_keep_current_recent_and_unrecognized(self):
        pairs = []
        for i in range(4):
            path = self.root / f"cert-{i:08d}"
            path.mkdir()
            (path / "cert.pem").touch()
            (path / "key.pem").touch()
            if i == 3:
                (path / "extra").touch()
            if i != 2:
                os.utime(path, (1, 1))
            pairs.append(path)
        (self.root / "cert-xxxxxxxx").symlink_to(pairs[0])
        self.assertEqual(retention.certificates(self.root, self.policy, pairs[0]), 1)
        self.assertEqual([p.exists() for p in pairs], [True, False, True, True])
        self.assertTrue((self.root / "cert-xxxxxxxx").is_symlink())

    def test_archives_keep_new_publication_even_after_clock_change(self):
        files = [self.root / f"backup-2026010{i}T000000000000Z.tar.gz" for i in range(1, 5)]
        for path in files:
            path.touch(mode=0o600)
        (self.root / "backup-20260105T000000000000Z.tar.gz").symlink_to(files[0])
        (self.root / "backup-manual.tar.gz").touch()
        self.assertEqual(retention.archives(self.root, self.policy, files[0]), 2)
        self.assertEqual([p.exists() for p in files], [True, False, False, True])
        self.assertTrue((self.root / "backup-manual.tar.gz").exists())

    def test_invalid_settings_do_not_delete_or_abort_caller(self):
        config = self.root / "policy.json"
        with patch.object(retention, "CONFIG", config), patch("sys.stderr"), patch("lib.retention.archives", autospec=True) as prune:
            for count in (0, -1, True, "7"):
                config.write_text(json.dumps(dict(self.policy, backup_count=count)))
                retention.cleanup(prune, self.root, self.root / "backup")
            prune.assert_not_called()
