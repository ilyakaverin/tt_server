import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lib import acme_webroot as acme


class WebrootTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "webroot"

    def test_creation_with_private_umask(self):
        old = os.umask(0o077)
        try:
            token_dir = acme.prepare(self.root)
        finally:
            os.umask(old)
        self.assertEqual(acme.prepare(self.root), token_dir)
        for directory in (self.root, token_dir.parent, token_dir):
            self.assertEqual(directory.stat().st_mode & 0o777, 0o755)

    def test_refuse_link_and_writable_directory(self):
        self.root.mkdir(mode=0o755)
        self.root.chmod(0o755)
        (self.root / ".well-known").symlink_to(self.root.parent)
        with self.assertRaises(ValueError):
            acme.prepare(self.root)
        self.root.chmod(0o777)
        with self.assertRaises(ValueError):
            acme.prepare(self.root)
        self.assertEqual(self.root.stat().st_mode & 0o777, 0o777)

    def test_probe_rejects_wrong_response_and_cleans_up(self):
        directory = acme.prepare(self.root)
        with patch.object(acme.http.client, "HTTPConnection") as factory:
            conn = factory.return_value
            conn.getresponse.return_value.status = 200
            conn.getresponse.return_value.read.return_value = b"wrong"
            with self.assertRaises(ValueError):
                acme.probe("vpn.test", directory)
            self.assertEqual(conn.request.call_args.kwargs["headers"], {"Host": "vpn.test"})
            self.assertEqual(list(directory.iterdir()), [])
            conn.request.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                acme.probe("vpn.test", directory)
            self.assertEqual(list(directory.iterdir()), [])

    def test_only_one_hostname(self):
        args = acme.certbot_args("vpn.test")
        self.assertIn("--webroot", args)
        self.assertNotIn("--standalone", args)
        self.assertEqual(args[args.index("-d") + 1:], ["vpn.test"])
