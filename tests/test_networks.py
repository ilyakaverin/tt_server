import tempfile
import unittest
from pathlib import Path
from lib.networks import merge


class NetworksTest(unittest.TestCase):
    def run_merge(self, data, family=4):
        with tempfile.TemporaryDirectory() as directory:
            paths = []
            for index, value in enumerate(data):
                path = Path(directory) / str(index)
                path.write_text(value, encoding="ascii")
                paths.append(path)
            return [str(net) for net in merge(paths, family)]

    def test_merge(self):
        self.assertEqual(self.run_merge(["192.0.2.0/25\n", "# comment\n192.0.2.128/25\n192.0.2.0/25\n"]), ["192.0.2.0/24"])

    def test_ipv6(self):
        self.assertEqual(self.run_merge(["2001:db8::/33\n2001:db8:8000::/33\n"], 6), ["2001:db8::/32"])

    def test_invalid(self):
        for value in ("", "# empty", "0.0.0.0/0", "192.0.2.1/24", "192.0.2.1", "2001:db8::/32", "bad", "0.0.0.0/1\n128.0.0.0/1"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.run_merge([value])


if __name__ == "__main__":
    unittest.main()
