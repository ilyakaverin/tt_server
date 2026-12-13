from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests import runtime_hardening as runtime


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.proc = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.status = {"NoNewPrivs": "1", "Seccomp": "2", "CapInh": "0",
                       "CapEff": "0400", "CapBnd": "0400", "CapPrm": "0400", "CapAmb": "0"}
        self.write_status()
        (self.proc / "limits").write_text("Max open files     1024      65536     files\n")

    def write_status(self, **changes):
        (self.proc / "status").write_text("".join(
            f"{k}:\t{v}\n" for k, v in (self.status | changes).items()))

    def test_limits_and_dropped_capabilities(self):
        self.assertEqual(runtime.process_limits(self.proc), (1024, 65536))
        self.write_status(CapEff="0")
        self.assertEqual(runtime.process_limits(self.proc), (1024, 65536))

    def test_missing_isolation_or_excess_capabilities(self):
        for key in self.status:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.write_status(**{key: "0401" if key.startswith("Cap") else "0"})
                runtime.process_limits(self.proc)

    def test_invalid_limits(self):
        for row in ("", "Max open files   2048 1024 files", "Max open files   bad 1024 files"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                (self.proc / "limits").write_text(row)
                runtime.process_limits(self.proc)

    @patch("subprocess.check_output")
    def test_unit_must_be_running_and_current(self, show):
        valid = "MainPID=51\nInvocationID=abcd\nActiveState=active\nNeedDaemonReload=no\n"
        show.return_value = valid
        self.assertEqual(runtime.invocation(), (51, "abcd"))
        for old, new in (("51", "0"), ("abcd", "0000"), ("active", "inactive"), ("no", "yes")):
            show.return_value = valid.replace(old, new)
            with self.subTest(old=old), self.assertRaises(ValueError):
                runtime.invocation()

    @patch("subprocess.run")
    @patch("pathlib.Path.read_bytes", return_value=b"unit")
    @patch("pathlib.Path.samefile", return_value=False)
    @patch("pathlib.Path.iterdir", return_value=[])
    @patch("time.sleep")
    @patch.object(runtime, "process_limits", return_value=(1024, 65536))
    @patch.object(runtime, "invocation", side_effect=[(51, "a"), (51, "b")])
    def test_restart_invalidates_measurements(self, *_):
        with self.assertRaisesRegex(ValueError, "changed"):
            runtime.observe(1)

    @patch.object(runtime, "prepare")
    def test_candidate_cleanup_on_success_and_failure(self, prepare):
        def create(path):
            path.mkdir()
            (path / "ipv4.txt").touch()

        def fail(path):
            create(path)
            raise ValueError("failed worker")

        cache = self.proc / "cache"
        cache.mkdir()
        prepare.side_effect = create
        runtime.check_feeds(cache)
        self.assertEqual(list(cache.iterdir()), [])
        prepare.side_effect = fail
        with self.assertRaisesRegex(ValueError, "failed worker"):
            runtime.check_feeds(cache)
        self.assertEqual(list(cache.iterdir()), [])
