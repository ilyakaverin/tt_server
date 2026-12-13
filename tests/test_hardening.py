import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from lib import fetch_lists
from tests.test_service_limits import unit


class HardeningTests(unittest.TestCase):
    def test_import_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("lib", "tests"):
                package = Path(tmp) / name
                package.mkdir()
                (package / "__init__.py").write_text("raise RuntimeError('shadowed')")
            subprocess.run([sys.executable, "-B", "-c", "import lib, tests"],
                           cwd=Path(__file__).resolve().parents[1], check=True,
                           env=dict(os.environ, PYTHONPATH=tmp))

    def test_endpoint_sandbox_and_privileged_gate(self):
        service = unit("trusttunnel.service")["Service"]
        for key in ("PrivateDevices", "ProtectKernelModules", "ProtectKernelLogs",
                    "ProtectKernelTunables", "ProtectControlGroups", "RestrictNamespaces",
                    "LockPersonality"):
            self.assertTrue(service.getboolean(key))
        self.assertEqual(service["SystemCallArchitectures"], "native")
        self.assertEqual(set(service["RestrictAddressFamilies"].split()),
                         {"AF_INET", "AF_INET6", "AF_NETLINK", "AF_UNIX"})
        self.assertEqual(service["ExecStartPre"], "+/bin/sh /opt/tt-server/scripts/firewall-ready.sh")

    @patch("os.geteuid", return_value=0)
    def test_worker_refuses_root(self, uid):
        with self.assertRaisesRegex(ValueError, "root"):
            fetch_lists.worker()

    @patch("os.geteuid", return_value=0)
    @patch("subprocess.Popen")
    def test_dynamic_user_failure_has_no_privileged_fallback(self, popen, uid):
        proc = popen.return_value.__enter__.return_value
        proc.stdout = io.BytesIO(b"")
        proc.wait.return_value = 1
        with self.assertRaisesRegex(ValueError, "worker failed"):
            fetch_lists.collect()
        self.assertIn("--property=DynamicUser=yes", popen.call_args.args[0])
        proc.stdout = io.BytesIO(b"x" * (fetch_lists.MAX_OUTPUT + 1))
        with self.assertRaisesRegex(ValueError, "oversized"):
            fetch_lists.collect()
        proc.kill.assert_called_once()

    @patch("lib.fetch_lists.collect")
    def test_reject_invalid_worker_output(self, collect):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "new"
            for data in (b"", b"bad", b"127.0.0.0/8\n\x00::1/128\n", b"a\x00b\x00c"):
                collect.return_value = data
                with self.assertRaises(ValueError):
                    fetch_lists.prepare(candidate)
                self.assertFalse(candidate.exists())
