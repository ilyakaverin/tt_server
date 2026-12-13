import tempfile
import unittest
from pathlib import Path
from tests.snapshot_fixture import stage
from lib.active_snapshot import active, commit_pointer
from lib.nft_transaction import update, recover


class TransactionTest(unittest.TestCase):
    def test_update_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = root / "store"
            candidate = root / "candidate"
            candidate.mkdir()
            (candidate / "ipv4.txt").write_text("192.0.2.0/24\n")
            (candidate / "ipv6.txt").write_text("2001:db8::/32\n")
            old = stage(candidate, store)
            commit_pointer(store, old.name)
            (candidate / "ipv4.txt").write_text("192.0.2.0/24\n198.51.100.0/26\n")
            new = stage(candidate, store, old)
            applied = []
            def fail_once(path):
                applied.append(path)
                if path == new:
                    raise RuntimeError("simulated failure")
            with self.assertRaises(RuntimeError):
                update(store, new.name, fail_once)
            self.assertEqual(applied, [new, old])
            self.assertEqual(active(store), old)
            self.assertFalse((store / "pending").exists())
            update(store, new.name, applied.append)
            self.assertEqual(active(store), new)
            (store / "pending").write_text(old.name + "\n")
            recover(store, applied.append)
            self.assertEqual(applied[-1], new)
            self.assertFalse((store / "pending").exists())
