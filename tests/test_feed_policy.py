import ipaddress
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lib.feed_policy import check_family, host_addresses
from lib.snapshots import stage


class FeedPolicyTests(unittest.TestCase):
    def test_rejected_ranges(self):
        for cidr in ("0.0.0.0/1", "8.0.0.0/11", "10.0.0.0/12", "100.64.0.0/16",
                     "127.0.0.1/32", "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16",
                     "198.51.96.0/20", "224.1.0.0/16", "240.0.0.0/16", "::1/128",
                     "fe80::/64", "fc00::/48", "ff02::/32", "::ffff:808:808/128",
                     "2001:db8::/32", "2002::/32", "3fff::/32", "2600::/27"):
            net = ipaddress.ip_network(cidr)
            with self.subTest(cidr=cidr), self.assertRaisesRegex(ValueError, "broad|unicast|overlap|non-global"):
                check_family([net], net.version)

    @patch("subprocess.check_output", return_value=b'[{"addr_info":[{"local":"8.8.8.8"}]}]')
    def test_interface_and_configured_addresses(self, output):
        protected = host_addresses(["2606:4700::1"])
        for net in map(ipaddress.ip_network, ["8.8.8.0/24", "2606:4700::/32"]):
            with self.assertRaisesRegex(ValueError, "overlap"):
                check_family([net], net.version, protected)

    def test_absolute_bounds(self):
        for version, base, length in [(4, "32.0.0.0", 18), (6, "2600::", 32)]:
            start = int(ipaddress.ip_address(base))
            width = 32 if version == 4 else 128
            def prefixes(count, bits):
                return [ipaddress.ip_network((start + (i << (width - bits + 1)), bits))
                        for i in range(count)]
            valid = prefixes(2048, length)
            check_family(valid, version)
            for count in (1999, 50001):
                with self.assertRaisesRegex(ValueError, "prefix count"):
                    check_family(prefixes(count, width), version)
            with self.assertRaisesRegex(ValueError, "coverage"):
                check_family(prefixes(2048, width), version)
            with self.assertRaisesRegex(ValueError, "coverage"):
                check_family(prefixes(8193, length - 3 if version == 6 else length), version)

    @patch("lib.snapshots.host_addresses", return_value=set())
    def test_collapsed_supernet_rejected_before_publication(self, addresses):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ipv4.txt").write_text("8.0.0.0/12\n8.16.0.0/12\n")
            (root / "ipv6.txt").write_text("2600::/32\n")
            for baseline in (None, root):
                with self.assertRaisesRegex(ValueError, "overly broad"):
                    stage(root, root / "store", baseline)
                self.assertFalse((root / "store").exists())
