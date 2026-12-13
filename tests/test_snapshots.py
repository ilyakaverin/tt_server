import tempfile
import unittest
from pathlib import Path
from tests.snapshot_fixture import stage


class SnapshotTest(unittest.TestCase):
    def test_stage_and_reject(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            candidate = root / "candidate"
            candidate.mkdir()
            (candidate / "ipv4.txt").write_text("192.0.2.0/24\n")
            (candidate / "ipv6.txt").write_text("2001:db8::/32\n")
            store = root / "store"
            first = stage(candidate, store)
            self.assertEqual(first, stage(candidate, store, first))
            (candidate / "ipv4.txt").write_text("198.51.100.0/24\n")
            with self.assertRaises(ValueError):
                stage(candidate, store, first)
            self.assertEqual((first / "ipv4.txt").read_text(), "192.0.2.0/24\n")
