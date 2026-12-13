import socket
import unittest
from unittest.mock import patch

from lib.install_network import check_domain, verified_network


class NetworkTests(unittest.TestCase):
    @patch("socket.getaddrinfo")
    def test_invalid_names_never_resolved(self, resolve):
        for name in ("", "host", "host.", "bad..org", "-a.org", "foo-.org",
                     "a" * 64 + ".org", "192.0.2.1", "https://example.org", "A.org"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                check_domain(name, [])
        resolve.assert_not_called()

    @patch("socket.getaddrinfo")
    def test_all_answers_must_match(self, resolve):
        for ips in ([], ["192.0.2.2"], ["192.0.2.1", "192.0.2.2"]):
            resolve.return_value = [(None, None, None, None, (ip, 0)) for ip in ips]
            with self.subTest(ips=ips), self.assertRaises(ValueError):
                check_domain("vpn.example.org", ["192.0.2.1"])
        resolve.side_effect = socket.gaierror("no address")
        with self.assertRaises(socket.gaierror):
            check_domain("vpn.example.org", ["192.0.2.1"])

    @patch("socket.getaddrinfo")
    @patch("subprocess.check_output")
    def test_dual_stack(self, output, resolve):
        output.side_effect = ['[{"dev":"eth0"}]', '''[{"addr_info":[
            {"scope":"global","local":"192.0.2.1"},
            {"scope":"global","local":"2001:db8::1"},
            {"scope":"link","local":"fe80::1"}]}]''']
        resolve.return_value = [(None, None, None, None, ("192.0.2.1", 0))]
        self.assertEqual(verified_network("vpn.example.org"), ("eth0", ["192.0.2.1", "2001:db8::1"]))
        resolve.assert_called_once_with("vpn.example.org.", None, socket.AF_INET, socket.SOCK_STREAM)

    @patch("subprocess.check_output")
    def test_ambiguous_route(self, output):
        output.return_value = '[{"dev":"eth0"},{"dev":"eth1"}]'
        with self.assertRaises(ValueError):
            verified_network("vpn.example.org")
