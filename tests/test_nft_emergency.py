import unittest
from lib.nft_emergency import render_emergency


class EmergencyTest(unittest.TestCase):
    def test_emergency(self):
        rules = render_emergency(65534)
        self.assertIn("table inet tt_emergency", rules)
        self.assertIn("meta skuid 65534 counter drop", rules)
        self.assertNotIn("flush", rules)
        for uid in (0, -1, 4294967295, "65534", True):
            with self.assertRaises(ValueError):
                render_emergency(uid)
