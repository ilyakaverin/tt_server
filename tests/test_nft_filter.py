import tempfile
import unittest
from pathlib import Path
from lib.nft_filter import render_filter


class FilterTest(unittest.TestCase):
    def test_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ipv4.txt").write_text("192.0.2.0/24\n")
            (root / "ipv6.txt").write_text("2001:db8::/32\n")
            rules = render_filter(root, 65534, "net0", ["198.51.100.1", "2001:db8:1::1"])
            self.assertIn('iifname "net0" ip daddr 198.51.100.1 udp dport 443', rules)
            accepts = [line.strip() for line in rules.splitlines() if line.endswith(" accept")]
            self.assertEqual(accepts, [
                "meta skuid 65534 ct direction reply ct mark & 0x40000000 == 0x40000000 counter accept"
            ])
            self.assertNotIn("udp sport 443", rules)
            self.assertIn("meta skuid 65534 ip6 daddr @blocked_v6 counter drop", rules)
            self.assertNotIn("flush", rules)
            for uid, interface, address in [(0, "net0", "198.51.100.1"), (65534, 'bad"name', "198.51.100.1"), (65534, "net0", "::")]:
                with self.assertRaises(ValueError):
                    render_filter(root, uid, interface, [address])

    def test_caddy_uses_only_local_tcp_replies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ipv4.txt").write_text("192.0.2.0/24\n")
            (root / "ipv6.txt").write_text("2001:db8::/32\n")
            rules = render_filter(root, 65534, "net0", ["198.51.100.1"], 8443)
            self.assertNotIn("hook input", rules)
            self.assertNotIn("ct mark", rules)
            self.assertNotIn("udp", rules)
            self.assertEqual([x.strip() for x in rules.splitlines() if "counter" in x], [
                'meta skuid 65534 oifname "lo" ip saddr 127.0.0.1 ip daddr 127.0.0.1 '
                'tcp sport 8443 ct direction reply counter accept',
                'meta skuid 65534 ip daddr @blocked_v4 counter drop',
                'meta skuid 65534 ip6 daddr @blocked_v6 counter drop',
            ])
