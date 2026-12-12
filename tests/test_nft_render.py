import tempfile
import unittest
from pathlib import Path
from lib.nft_render import render


class NftRenderTest(unittest.TestCase):
    def test_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ipv4.txt").write_text("192.0.2.0/25\n192.0.2.128/25\n")
            (root / "ipv6.txt").write_text("2001:db8::/32\n")
            result = render(root)
            self.assertIn("table inet tt_filter {", result)
            self.assertIn("type ipv4_addr", result)
            self.assertIn("type ipv6_addr", result)
            self.assertIn("192.0.2.0/24", result)
            self.assertIn("2001:db8::/32", result)
            self.assertNotIn("flush", result)
            self.assertNotIn("chain ", result)
            (root / "ipv6.txt").write_text("::/0\n")
            with self.assertRaises(ValueError):
                render(root)
