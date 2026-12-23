import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lib import cert_deploy, doctor, endpoint_health


class Deployment(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.root = base / "endpoint"
        self.live = base / "live" / "example.org"
        self.live.mkdir(parents=True)
        (self.root / "certs").mkdir(parents=True)
        (self.root / "hosts.toml").write_text(
            '[[main_hosts]]\nhostname="example.org"\ncert_chain_path="certs/cert.pem"\n'
            'private_key_path="certs/key.pem"\n')
        self.cert = self.root / "certs/cert.pem"
        self.key = self.root / "certs/key.pem"
        self.cert.write_bytes(b"old")
        self.key.write_bytes(b"old key")
        (self.live / "fullchain.pem").write_bytes(b"new")
        (self.live / "privkey.pem").write_bytes(b"new key")
        self.enterContext(patch.dict(os.environ, RENEWED_LINEAGE=str(self.live)))
        self.enterContext(patch.object(cert_deploy, "Path", side_effect=lambda path: {
            "/opt/trusttunnel": self.root,
            "/etc/letsencrypt/live": self.live.parent,
        }.get(path, Path(path))))
        self.enterContext(patch.object(cert_deploy, "runtime_lock", side_effect=lambda *_: (base / "lock").open("a")))
        self.enterContext(patch.object(cert_deploy, "managed_port", return_value=443))
        self.enterContext(patch("os.geteuid", return_value=0))
        self.enterContext(patch("os.umask"))
        self.enterContext(patch("os.chown"))
        self.enterContext(patch("shutil.chown"))
        mkdir = tempfile.mkdtemp
        self.enterContext(patch("tempfile.mkdtemp", side_effect=lambda *a, **kw: mkdir(dir=base)))
        self.enterContext(patch("subprocess.run")).return_value.returncode = 0
        self.cleanup = self.enterContext(patch.object(cert_deploy.retention, "cleanup"))
        self.ready = self.enterContext(patch.object(cert_deploy, "wait_ready"))
        self.commands = self.enterContext(patch.object(cert_deploy, "run", side_effect=self.command))

    def command(self, *args):
        if args[0] == "openssl":
            return b"public key"
        if args[0] == "systemctl" and args[-1] == "trusttunnel.service":
            return b""
        raise RuntimeError("website unavailable, full doctor would fail")

    def test_other_lineage_is_logged_without_paths(self):
        import io
        os.environ["RENEWED_LINEAGE"] = "/private/other-0001"
        with patch("sys.stderr", new_callable=io.StringIO) as stderr:
            cert_deploy.main()
        self.assertIn("RENEWED_LINEAGE", stderr.getvalue())
        self.assertNotIn("private", stderr.getvalue())
        self.commands.assert_not_called()
        self.assertEqual(self.cert.read_bytes(), b"old")

    def test_deploy_independent_of_website(self):
        with self.assertRaises(ValueError):
            doctor.certificate_matches(self.root)
        cert_deploy.main()
        self.ready.assert_called_once()
        self.cleanup.assert_called_once()
        doctor.certificate_matches(self.root)
        self.assertEqual(self.key.read_bytes(), b"new key")
        self.assertEqual(self.key.stat().st_mode & 0o777, 0o640)

    def test_rollback_retry_and_unchanged(self):
        self.ready.side_effect = [ValueError("no UDP listener"), None]
        with self.assertRaises(ValueError):
            cert_deploy.main()
        self.cleanup.assert_not_called()
        self.assertEqual(self.cert.read_bytes(), b"old")
        self.assertEqual(self.key.read_bytes(), b"old key")
        os.environ.pop("RENEWED_LINEAGE")
        cert_deploy.main()
        doctor.certificate_matches(self.root)
        self.commands.reset_mock()
        cert_deploy.main()
        self.cleanup.assert_called_once()
        self.assertTrue(all(c.args[0] == "openssl" for c in self.commands.call_args_list))


class Readiness(unittest.TestCase):
    @patch("time.sleep")
    @patch("subprocess.run")
    @patch("subprocess.check_output")
    @patch.object(Path, "read_text", return_value='{"port":443}')
    def test_wait_for_both_listeners_owned_by_main_pid(self, config, output, run, sleep):
        output.side_effect = ["12", "pid=12,", "pid=123,", "12", "pid=12,", "pid=12,"]
        endpoint_health.wait_ready()
        sleep.assert_called_once_with(1)
        self.assertEqual(run.call_count, 2)

    @patch("time.monotonic", side_effect=[0, 10])
    @patch("subprocess.run")
    @patch.object(endpoint_health, "listeners", side_effect=ValueError("no TCP listener"))
    def test_timeout(self, listeners, run, clock):
        with self.assertRaisesRegex(ValueError, "no TCP"):
            endpoint_health.wait_ready()
