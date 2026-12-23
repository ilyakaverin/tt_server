from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from lib import caddy_endpoint as endpoint
from lib import firewall_ready


class LocalEndpointTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.clients = self.root / "credentials.toml"
        self.vpn = self.root / "vpn.toml"
        self.password = 'test-"escape\\Ю'
        endpoint.create(self.root, "vpn.test", "tester", self.password)

    def test_standalone(self):
        target = self.root / "standalone"
        target.mkdir(mode=0o700)
        endpoint.create(target, "vpn.test", "tester", self.password, standalone=True)
        endpoint.validate(target, standalone=True)
        vpn = tomllib.loads((target / "vpn.toml").read_text())
        self.assertEqual(vpn["listen_address"], "0.0.0.0:443")
        self.assertEqual(set(vpn["listen_protocols"]), {"http1", "http2", "quic"})
        self.assertIs(vpn["allow_private_network_connections"], False)
        self.assertFalse(any((target / "certs").iterdir()))
        with self.assertRaises(ValueError):
            endpoint.validate(target)

    def test_roundtrip(self):
        endpoint.validate(self.root)
        self.assertEqual(self.clients.stat().st_mode & 0o777, 0o600)
        self.assertEqual(tomllib.loads(self.clients.read_text())["client"][0]["password"],
                         self.password)
        self.assertEqual(tomllib.loads(self.vpn.read_text())["listen_protocols"], {"http2": {}})
        self.assertFalse((self.root / "certs/key.pem").exists())
        with self.assertRaises(FileExistsError):
            endpoint.create(self.root, "vpn.test", "other", "temporary")

    def test_invalid_clients(self):
        for text in ("", "client=[]", "client=[1]", "[[client]]", "client=secret",
                     '[[client]]\nusername="a"\npassword=" "',
                     '[[client]]\nusername="a"\npassword=1',
                     self.clients.read_text() + "\n[[client]]"):
            self.clients.write_text(text)
            with self.assertRaises(ValueError) as caught:
                endpoint.validate(self.root)
            self.assertNotIn("secret", str(caught.exception))

    def test_permissions_and_link(self):
        self.clients.chmod(0o644)
        with self.assertRaises(ValueError):
            endpoint.validate(self.root)
        other = self.clients.rename(self.root / "original")
        other.chmod(0o600)
        self.clients.symlink_to(other)
        with self.assertRaises(ValueError):
            endpoint.validate(self.root)

    def test_configuration_drift(self):
        original = self.vpn.read_text()
        for old, new in (("127.0.0.1", "0.0.0.0"), ("8443", "443"),
                         ("credentials.toml", "other.toml"), ("false", "true"),
                         ("http2]", "http2]\n[listen_protocols.quic]")):
            self.vpn.write_text(original.replace(old, new))
            with self.assertRaises(ValueError):
                endpoint.validate(self.root)

    def test_gate_before_activation(self):
        with patch("sys.argv", ["firewall_ready"]), \
                patch.object(Path, "read_text", return_value='{"port":8443}'), \
                patch.object(firewall_ready.subprocess, "check_output", return_value=b"100"), \
                patch.object(firewall_ready, "validate", side_effect=ValueError("empty")), \
                patch.object(firewall_ready, "activate") as activate:
            with self.assertRaisesRegex(ValueError, "empty"):
                firewall_ready.main()
            activate.assert_not_called()

    def test_inconsistent_port_cannot_skip_authentication(self):
        with patch("sys.argv", ["firewall_ready"]), \
                patch.object(Path, "read_text", return_value='{"port":443}'), \
                patch.object(firewall_ready.subprocess, "check_output", return_value=b"100"), \
                patch.object(firewall_ready, "checked_vpn", return_value={"listen_address": endpoint.ADDRESS}), \
                patch.object(firewall_ready, "activate") as activate:
            with self.assertRaisesRegex(SystemExit, "modes disagree"):
                firewall_ready.main()
            activate.assert_not_called()
