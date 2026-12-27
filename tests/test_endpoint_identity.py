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

    def check(self, uid=991, **kwargs):
        identity.check_identity(uid, cgroups=self.root, proc=self.root, **kwargs)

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

    ACTIVE = "ActiveState=active\nInvocationID=" + "a" * 32

    def watch(self, after=None, *, before=ACTIVE, unit=None, table_error=None, port=443, sequence=None):
        replies = [before, b"991", unit or self.show.return_value, after]
        self.show.side_effect = sequence or replies
        config = self.root / "firewall.json"
        config.write_text('{"interface":"eth0","addresses":[],"port":%d}' % port)
        with patch.object(firewall_watch, "Path", return_value=config), \
                patch.object(firewall_watch, "check_identity", self.check), \
                patch.object(firewall_watch, "check", side_effect=table_error) as guard, \
                patch("builtins.print") as log:
            firewall_watch.main()
            return log.call_args.args[0], guard.call_count

    def test_local_policy_failure_rechecks_invocation(self):
        with patch.object(firewall_watch, "validate", side_effect=ValueError("policy")):
            with self.assertRaisesRegex(ValueError, "policy"):
                self.watch(self.ACTIVE, port=8443)
            message, calls = self.watch(self.ACTIVE.replace("a" * 32, "b" * 32), port=8443)
            self.assertIn("SKIPPED", message)
            self.assertEqual(calls, 0)

    def test_one_timeout_recovers_during_state_or_identity_read(self):
        for index in (0, 2):
            self.show.reset_mock()
            replies = [self.ACTIVE, b"991", self.show.return_value]
            replies.insert(index, subprocess.TimeoutExpired("systemctl", 5))
            self.assertEqual(self.watch(sequence=replies), ("FIREWALL READY", 1))
            self.assertEqual(self.show.call_args_list[index].kwargs["timeout"], 5)
            self.assertEqual(self.show.call_args_list[index+1].kwargs["timeout"], 2)

    def test_timeout_budget_is_shared(self):
        timeout = subprocess.TimeoutExpired("systemctl", 5)
        with self.assertRaises(subprocess.TimeoutExpired):
            self.watch(sequence=[timeout, timeout])
        self.assertEqual(self.show.call_count, 2)
        with self.assertRaises(subprocess.TimeoutExpired):
            self.watch(sequence=[timeout, self.ACTIVE, b"991", timeout, self.ACTIVE])

    def test_timeout_on_recheck_preserves_failure(self):
        replies = [self.ACTIVE, b"991", self.show.return_value,
                   subprocess.TimeoutExpired("systemctl", 5), self.ACTIVE]
        with self.assertRaisesRegex(ValueError, "table mismatch"):
            self.watch(sequence=replies, table_error=ValueError("table mismatch"))

    def test_expired_budget_fails_closed(self):
        with patch("time.monotonic", side_effect=[0, 13]):
            with self.assertRaises(TimeoutError):
                self.watch()
        self.show.assert_not_called()

    def test_watchdog_ready(self):
        self.assertEqual(self.watch(), ("FIREWALL READY", 1))
        self.assertEqual(self.show.call_count, 3)

    def test_inactive_before_checks(self):
        message, calls = self.watch(before="ActiveState=inactive\nInvocationID=")
        self.assertIn("SKIPPED", message)
        self.assertEqual((calls, self.show.call_count), (0, 1))

    def test_inactive_and_start_pre_during_identity(self):
        for state, unit in (
            ("inactive", self.show.return_value.replace(identity.CGROUP, "")),
            ("activating", self.show.return_value.replace("MainPID=17", "MainPID=0")),
        ):
            with self.subTest(state=state):
                message, calls = self.watch(self.ACTIVE.replace("=active", "=" + state), unit=unit)
                self.assertIn("SKIPPED", message)
                self.assertEqual(calls, 0)

    def test_removed_cgroup_during_restart(self):
        (self.group / "cgroup.procs").unlink()
        self.group.rmdir()
        message, calls = self.watch("ActiveState=inactive\nInvocationID=")
        self.assertIn("SKIPPED", message)
        self.assertEqual(calls, 0)
        with self.assertRaises(FileNotFoundError):
            self.watch(self.ACTIVE)

    def test_changed_invocation_during_table_check(self):
        message, calls = self.watch(self.ACTIVE.replace("a" * 32, "b" * 32),
                                   table_error=ValueError("table mismatch"))
        self.assertIn("SKIPPED", message)
        self.assertEqual(calls, 1)

    def test_watchdog_propagates_identity_failure(self):
        unit = self.show.return_value.replace("User=trusttunnel", "User=root")
        with self.assertRaisesRegex(ValueError, "unexpected User"):
            self.watch(self.ACTIVE, unit=unit)

    def test_same_invocation_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "table mismatch"):
            self.watch(self.ACTIVE, table_error=ValueError("table mismatch"))
        (self.root / "18/status").write_text("Uid: 0 0 0 0")
        with self.assertRaisesRegex(ValueError, "unexpected process UID"):
            self.watch(self.ACTIVE)

    def test_unreadable_properties_fail_closed(self):
        for bad in (subprocess.CalledProcessError(1, "systemctl"), "ActiveState=inactive",
                    "InvocationID=\nActiveState=active", "InvocationID=x\nActiveState=",
                    self.ACTIVE + "\nActiveState=inactive"):
            with self.subTest(bad=bad):
                with self.assertRaises((ValueError, subprocess.SubprocessError)):
                    self.watch(before=bad)
                with self.assertRaises((ValueError, subprocess.SubprocessError)):
                    self.watch(bad, table_error=OSError("table unavailable"))
