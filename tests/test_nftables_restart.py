import unittest
from unittest.mock import patch

from tests.nftables_restart import ENDPOINT, FIREWALL, TRANSITIONS, healthy_sample, sample, unit, verify


def state(invocation, *times):
    return {"InvocationID": invocation, **{
        key + "TimestampMonotonic": str(value)
        for key, value in zip(TRANSITIONS, times)
    }}


class RestartTests(unittest.TestCase):
    def setUp(self):
        self.before = state("old"), state("old-fw"), 1
        self.endpoint = state("new", 10, 20, 70, 80)
        self.firewall = state("new-fw", 30, 40, 50, 60)
        self.after = self.endpoint, self.firewall, 2

    def test_ordered(self):
        verify(self.before, self.after, 9)

    def test_overlap_or_inconclusive_time(self):
        for stop, start in ((31, 70), (30, 70), (20, 59), (20, 60), (0, 70)):
            with self.subTest(stop=stop, start=start), self.assertRaises(ValueError):
                verify(self.before, (state("new", 10, stop, start, 80), self.firewall, 2), 9)
        with self.assertRaises(ValueError):
            verify(self.before, self.after, 11)

    def test_unchanged_objects(self):
        for index in range(3):
            after = list(self.after)
            after[index] = self.before[index]
            with self.subTest(index=index), self.assertRaises(ValueError):
                verify(self.before, after, 9)

    @patch("tests.nftables_restart.subprocess.run")
    def test_changes_during_doctor(self, run):
        with patch("tests.nftables_restart.sample", side_effect=[self.before, self.after]):
            with self.assertRaisesRegex(ValueError, "during doctor"):
                healthy_sample()
        run.assert_called_once_with(["make", "doctor"], check=True)

    @patch("tests.nftables_restart.subprocess.check_output")
    def test_loaded_dependencies_and_gate(self, output):
        lines = ["ActiveState=active", "InvocationID=abcd", f"After=network.target {FIREWALL}",
                 f"PartOf={FIREWALL}", "ExecStartPre={ path=/bin/sh ; argv[]=/bin/sh "
                 "/opt/tt-server/scripts/firewall-ready.sh ; }"]
        output.return_value = "\n".join(lines)
        self.assertEqual(unit(ENDPOINT)["InvocationID"], "abcd")
        for index in range(len(lines)):
            changed = lines.copy()
            changed[index] = lines[index].split("=")[0] + "="
            output.return_value = "\n".join(changed)
            with self.subTest(index=index), self.assertRaises(ValueError):
                unit(ENDPOINT)

    @patch("tests.nftables_restart.unit")
    @patch("tests.nftables_restart.subprocess.check_output")
    def test_table_handle(self, output, read_unit):
        read_unit.side_effect = [self.endpoint, self.firewall]
        output.return_value = b'{"nftables":[{"metainfo":{}},{"table":{"handle":2}}]}'
        self.assertEqual(sample(), self.after)
        for raw in (b'{"nftables":[]}', b'{"nftables":[{"table":{"handle":null}}]}'):
            output.return_value = raw
            with self.assertRaises(ValueError):
                sample()
