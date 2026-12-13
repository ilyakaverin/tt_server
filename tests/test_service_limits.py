"""Check the endpoint policy and the watchdog's explicit stop path."""
import configparser
from pathlib import Path
import unittest


def unit(name):
    config = configparser.ConfigParser(interpolation=None)
    config.optionxform = str
    with (Path(__file__).resolve().parents[1] / "systemd" / name).open() as stream:
        config.read_file(stream)
    return config


class ServiceLimitsTests(unittest.TestCase):
    def test_repeated_startup_failure_hits_limit(self):
        endpoint = unit("trusttunnel.service")
        self.assertEqual(endpoint["Unit"]["StartLimitIntervalSec"], "60s")
        self.assertEqual(endpoint["Unit"].getint("StartLimitBurst"), 5)
        self.assertEqual(endpoint["Service"]["Restart"], "on-failure")
        self.assertEqual(endpoint["Service"]["RestartSec"], "3")

    def test_watchdog_stops_the_unit_with_bounded_timeout(self):
        watch = unit("tt-firewall-watch.service")
        stop = unit(watch["Unit"]["OnFailure"])
        self.assertEqual(stop["Service"]["ExecStart"], "/usr/bin/systemctl stop trusttunnel.service")
        endpoint = unit("trusttunnel.service")["Service"]
        self.assertEqual(endpoint["TimeoutStopSec"], "10s")
        self.assertTrue(endpoint.getboolean("SendSIGKILL", fallback=True))
