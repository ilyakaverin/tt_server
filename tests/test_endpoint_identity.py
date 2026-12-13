from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from lib import endpoint_identity as identity
from lib import firewall_watch


class IdentityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.group = self.root / "system.slice/trusttunnel.service"
        self.group.mkdir(parents=True)
        (self.group / "cgroup.procs").write_text("17\n18\n")
        for pid in ("17", "18"):
            (self.root / pid).mkdir()
            (self.root / pid / "status").write_text("Name:\ttt\nUid:\t991 991 991 991\n")
        self.show = self.enterContext(patch.object(subprocess, "check_output"))
        self.show.return_value = """MainPID=17
ControlGroup=/system.slice/trusttunnel.service
User=trusttunnel
FragmentPath=/etc/systemd/system/trusttunnel.service
DropInPaths=
ExecStartPre={ path=/bin/sh ; argv[]=/bin/sh /opt/tt-server/scripts/firewall-ready.sh ; ignore_errors=no ; start_time=[n/a] ; pid=16 ; code=exited ; status=0 }
"""

    def check(self, uid=991):
        identity.check_identity(uid, cgroups=self.root, proc=self.root)

    def test_project_unit(self):
        self.check()
        with self.assertRaises(ValueError):
            self.check(0)

    def test_reject_unit_changes(self):
        original = self.show.return_value
        for before, after in (
            ("User=trusttunnel", "User=root"),
            ("DropInPaths=", "DropInPaths=/etc/systemd/system/trusttunnel.service.d/user.conf"),
            ("/etc/systemd", "/usr/lib/systemd"),
            ("firewall-ready.sh", "other.sh"),
            ("ignore_errors=no", "ignore_errors=yes"),
            ("ExecStartPre=", "ExecStartPre=other\nExecStartPre="),
            ("ControlGroup=/system.slice", "ControlGroup=/other.slice"),
            ("MainPID=17", "MainPID=19"),
        ):
            with self.subTest(change=before), self.assertRaises(ValueError):
                self.show.return_value = original.replace(before, after)
                self.check()

    def test_every_uid_of_every_process(self):
        for pid in ("17", "18"):
            status = self.root / pid / "status"
            for index in range(4):
                values = ["991"] * 4
                values[index] = "0"
                status.write_text("Uid: " + " ".join(values))
                with self.subTest(pid=pid, index=index), self.assertRaises(ValueError):
                    self.check()
            status.write_text("Uid: 991 991 991 991")

    def test_missing_status_and_subgroup(self):
        (self.root / "18/status").unlink()
        with self.assertRaises(FileNotFoundError):
            self.check()
        (self.group / "nested").mkdir()
        with self.assertRaisesRegex(ValueError, "child cgroup"):
            self.check()

    def test_watchdog_propagates_identity_failure(self):
        self.show.side_effect = [b"991", self.show.return_value.replace("User=trusttunnel", "User=root")]
        with patch.object(Path, "read_text", return_value="{}"), patch.object(firewall_watch, "check") as guard:
            with self.assertRaisesRegex(ValueError, "unexpected User"):
                firewall_watch.main()
            guard.assert_not_called()
