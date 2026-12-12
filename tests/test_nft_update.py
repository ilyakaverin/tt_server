import tempfile
import unittest
from pathlib import Path
from lib.nft_update import render_update


class UpdateTest(unittest.TestCase):
    def test_update(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ipv4.txt").write_text("192.0.2.0/24\n")
            (root / "ipv6.txt").write_text("2001:db8::/32\n")
            result = render_update(root)
            self.assertTrue(result.startswith("flush set inet tt_filter blocked_v4\nflush set inet tt_filter blocked_v6\n"))
            self.assertIn("add element inet tt_filter blocked_v4 {\n    192.0.2.0/24", result)
            self.assertIn("add element inet tt_filter blocked_v6 {\n    2001:db8::/32", result)
            self.assertNotIn("flush ruleset", result)
            self.assertNotIn("chain ", result)
            (root / "ipv6.txt").write_text("")
            with self.assertRaises(ValueError):
                render_update(root)
