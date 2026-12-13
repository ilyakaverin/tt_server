import tempfile
import unittest
from pathlib import Path
from tests.snapshot_fixture import stage
from lib.active_snapshot import active, verify, commit_pointer


class ActiveTest(unittest.TestCase):
    def test_pointer_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            candidate = root / "candidate"
            candidate.mkdir()
            (candidate / "ipv4.txt").write_text("192.0.2.0/24\n")
            (candidate / "ipv6.txt").write_text("2001:db8::/32\n")
            store = root / "store"
            snapshot = stage(candidate, store)
            with self.assertRaises(FileNotFoundError):
                active(store)
            commit_pointer(store, snapshot.name)
            self.assertEqual(active(store), snapshot)
            with self.assertRaises(ValueError):
                commit_pointer(store, "../bad")
            self.assertEqual(active(store), snapshot)
            (snapshot / "ipv4.txt").write_text("198.51.100.0/24\n")
            with self.assertRaises(ValueError):
                active(store)
