import fcntl
import shutil
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lib import backup, nft_guard
from lib.active_snapshot import commit_pointer
from tests.snapshot_fixture import stage


class BackupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "lists"
        (self.root / "ipv6.txt").write_text("2001:db8::/32\n")
        (self.root / "ipv4.txt").write_text("192.0.2.0/24\n")
        self.old = stage(self.root, self.store)
        (self.root / "ipv4.txt").write_text("198.51.100.0/24\n")
        self.new = stage(self.root, self.store)
        commit_pointer(self.store, self.old.name)

    def test_snapshot_survives_concurrent_replacement(self):
        path = self.root / "backup.tar.gz"
        with tarfile.open(path, "w:gz") as archive:
            add = archive.add

            def replace_then_add(*args, **kwargs):
                if self.old.exists():
                    with (self.store / ".lock").open("r") as writer:
                        fcntl.flock(writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        commit_pointer(self.store, self.new.name)
                        shutil.rmtree(self.old)
                return add(*args, **kwargs)

            with patch.object(archive, "add", replace_then_add):
                backup.add_snapshot(archive, self.store, self.root)
        with tarfile.open(path) as archive:
            base = str(self.store).lstrip("/")
            pointer = archive.extractfile(base + "/active").read().decode()
            self.assertEqual(pointer, self.old.name + "\n")
            self.assertEqual(archive.extractfile(f"{base}/{self.old.name}/ipv4.txt").read(),
                             b"192.0.2.0/24\n")
        self.assertFalse(list(self.root.glob(".lists-*")))

    def test_shared_readers_exclude_writers(self):
        real_flock = fcntl.flock

        def nonblocking(lock, mode):
            real_flock(lock, mode | fcntl.LOCK_NB)

        copy_file = shutil.copy2

        def check_lock(source, target):
            with (self.store / ".lock").open("r") as other:
                with self.assertRaises(BlockingIOError):
                    real_flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return copy_file(source, target)

        with (self.store / ".lock").open("r") as reader, patch.object(fcntl, "flock", nonblocking):
            real_flock(reader, fcntl.LOCK_SH)
            with patch.object(nft_guard.subprocess, "check_output", return_value=b'{"nftables":[]}'):
                nft_guard.check(self.store, 991, "eth0", ["192.0.2.1"])
            with tarfile.open(self.root / "test.tar", "w") as archive:
                backup.add_snapshot(archive, self.store, self.root)
        with patch.object(shutil, "copy2", side_effect=check_lock):
            with tarfile.open(self.root / "locked.tar", "w") as archive:
                backup.add_snapshot(archive, self.store, self.root)

    def test_corruption_aborts_and_cleans_up(self):
        (self.old / "ipv4.txt").write_text("invalid")
        with tarfile.open(self.root / "test.tar", "w") as archive:
            with self.assertRaisesRegex(ValueError, "checksum"):
                backup.add_snapshot(archive, self.store, self.root)
            self.assertFalse(archive.getmembers())
        self.assertFalse(list(self.root.glob(".lists-*")))
