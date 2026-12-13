from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lib.endpoint_config import checked_vpn
from lib.install_network import check_network


class ForwardingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "vpn.toml"

    def test_pinned_defaults_and_wizard_forms(self):
        for text in ("", "[forward_protocol.direct]", "[forward_protocol]\ndirect = {}",
                     'allow_private_network_connections = false\n[forward_protocol.direct]\n'
                     '[reverse_proxy]\nserver_address = "127.0.0.1:8080"'):
            with self.subTest(text=text):
                self.path.write_text('listen_address = "0.0.0.0:443"\n' + text)
                self.assertEqual(checked_vpn(self.path)["listen_address"], "0.0.0.0:443")

    def test_reject_proxy_mixed_and_unknown_modes(self):
        for text in ('[forward_protocol.socks5]\naddress="secret"',
                     '[forward_protocol.direct]\n[forward_protocol.socks5]',
                     '[forward_protocol.other]', 'forward_protocol="direct"',
                     '[forward_protocol]', '[forward_protocol.direct]\nunknown=true'):
            with self.subTest(text=text):
                self.path.write_text(text)
                with self.assertRaisesRegex(ValueError, "direct forwarding") as caught:
                    checked_vpn(self.path)
                self.assertNotIn("secret", str(caught.exception))

    def test_reject_private_access_and_non_boolean(self):
        for value in ("true", "0", '"false"', "[]"):
            with self.subTest(value=value):
                self.path.write_text(f"allow_private_network_connections = {value}")
                with self.assertRaisesRegex(ValueError, "allow_private_network_connections"):
                    checked_vpn(self.path)

    def test_malformed_toml_redacted(self):
        for data in (b'password = secret', b'password = "\xff"'):
            self.path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "^Invalid vpn.toml syntax or encoding$"):
                checked_vpn(self.path)


@patch("lib.install_network.default_network")
class DriftTests(unittest.TestCase):
    config = {"interface": "eth0", "addresses": ["192.0.2.1", "2001:db8::1"]}

    def test_equivalent_addresses(self, network):
        network.return_value = ("eth0", ["2001:0db8::1", "192.0.2.1"])
        check_network(self.config)

    def test_address_changes(self, network):
        for addresses, expected in (
                (["192.0.2.2", "2001:db8::1"], "IPv4 added 1, removed 1"),
                (["192.0.2.1"], "IPv6 added 0, removed 1"),
                (self.config["addresses"] + ["2001:db8::2"], "IPv6 added 1, removed 0"),
                (["2001:db8::1"], "No global-scope IPv4")):
            with self.subTest(addresses=addresses):
                network.return_value = ("eth0", addresses)
                with self.assertRaisesRegex(ValueError, expected):
                    check_network(self.config)

    def test_changed_route(self, network):
        network.return_value = ("eth1", self.config["addresses"])
        with self.assertRaisesRegex(ValueError, "interface changed"):
            check_network(self.config)


class DoctorTests(unittest.TestCase):
    def test_reports_both_failures_without_mutation(self):
        import io
        from contextlib import redirect_stdout
        from lib import doctor

        out = io.StringIO()
        with patch.object(doctor, "checked_vpn", side_effect=ValueError("unsafe forwarding")), \
                patch.object(doctor, "check_network", side_effect=ValueError("address drift")), \
                patch.object(Path, "read_text", return_value='{"interface":"eth0","addresses":[],"port":443}'), \
                patch.object(doctor.subprocess, "check_output", return_value="991") as output, \
                patch.object(doctor.subprocess, "run") as run:
            for name in ("check_identity", "check_timer", "check_refresh", "check",
                         "listeners", "certificate_matches"):
                self.enterContext(patch.object(doctor, name))
            run.return_value.returncode = 1
            with redirect_stdout(out):
                self.assertEqual(doctor.main(), 1)
            self.assertIn("unsafe forwarding", out.getvalue())
            self.assertIn("address drift", out.getvalue())
            self.assertEqual(out.getvalue().count("FAIL:"), 2)
            self.assertIn("DOCTOR FAILED", out.getvalue())
            for call in output.call_args_list + run.call_args_list:
                if call.args[0][0] == "systemctl":
                    self.assertIn(call.args[0][1], ("is-active", "is-enabled"))
