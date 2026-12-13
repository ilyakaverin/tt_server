"""Run website.sh against a temporary tree and stubbed system commands."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class WebsiteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        repo = Path(__file__).resolve().parents[1]
        for name in ("opt/tt-server/templates", "opt/trusttunnel", "opt/space-creating/public",
                     "etc/nginx/sites-enabled", "etc/nginx/sites-available", "run", "opt/tt-server/scripts", "bin"):
            (self.root / name).mkdir(parents=True)
        (self.root / "opt/tt-server/templates/nginx-website.conf").touch()
        (self.root / "opt/space-creating/public/index.html").touch()
        self.vpn = self.root / "opt/trusttunnel/vpn.toml"
        self.original = 'listen_address = "0.0.0.0:443"\n'
        self.vpn.write_text(self.original)
        self.vpn.chmod(0o640)
        script = (repo / "scripts/website.sh").read_text()
        for prefix in ("/opt/", "/run/", "/var/", "/etc/"):
            script = script.replace(prefix, "$ROOT" + prefix)
        self.script = self.root / "website.sh"
        self.script.write_text(script)
        (self.root / "opt/tt-server/scripts/lock-path.sh").write_text('echo "$ROOT/run/website.lock"')
        self.stub("id", "echo 0")
        self.stub("nginx", "exit 0")
        self.stub("curl", "exit 0")
        self.stub("git", "echo https://github.com/ilyakaverin/space-creating.git")
        self.stub("systemctl", """
echo "$*" >>"$ROOT/log"
case "$1" in
  restart)
    if [[ $CASE == restart ]] && grep -q reverse_proxy "$ROOT/opt/trusttunnel/vpn.toml"; then exit 1; fi ;;
  show) echo start-limit-hit ;;
  start) if [[ $CASE == watchdog ]]; then exit 1; fi ;;
esac
""")
        self.stub("python3", """
if [[ $1 != -m ]]; then exec "$PYTHON" "$@"; fi
[[ $2 == lib.endpoint_health ]] || exit 99
echo ready >>"$ROOT/log"
case "$CASE" in
  unavailable) exit 1 ;;
  timeout) if grep -q reverse_proxy "$ROOT/opt/trusttunnel/vpn.toml"; then exit 1; fi ;;
  late) if grep -q 'start tt-firewall-watch' "$ROOT/log"; then exit 1; fi ;;
esac
""")

    def stub(self, name, body):
        path = self.root / "bin" / name
        path.write_text("#!/bin/bash\nset -eu\n" + body)
        path.chmod(0o700)

    def invoke(self, case):
        import sys
        log = self.root / "log"
        log.write_text("")
        result = subprocess.run(["bash", str(self.script)], text=True, capture_output=True,
                                env=dict(ROOT=str(self.root), CASE=case, PYTHON=sys.executable,
                                         PATH=f"{self.root}/bin:/usr/bin:/bin"))
        self.assertEqual(result.returncode == 0, case == "ok", result.stderr)
        self.assertEqual("WEBSITE READY" in result.stdout, case == "ok")
        self.assertEqual(self.vpn.stat().st_mode & 0o777, 0o640)
        self.assertFalse(list(self.vpn.parent.glob("*.staged.*")))
        return log.read_text().splitlines(), result.stderr

    def test_setup_and_repeat(self):
        log, _ = self.invoke("ok")
        self.assertEqual(log[-4:], ["restart trusttunnel.service", "ready",
                                    "start tt-firewall-watch.service", "ready"])
        log, _ = self.invoke("ok")
        self.assertNotIn("restart trusttunnel.service", log)
        self.assertEqual(log.count("ready"), 2)
        self.assertEqual(self.vpn.read_text().count("[reverse_proxy]"), 1)

    def test_restart_or_readiness_failure_restores_config(self):
        for case in ("restart", "timeout", "unavailable"):
            with self.subTest(case=case):
                log, err = self.invoke(case)
                self.assertEqual(self.vpn.read_text(), self.original)
                self.assertEqual(log.count("restart trusttunnel.service"), 2)
                self.assertEqual(log[-3:], ["reset-failed trusttunnel.service",
                                            "restart trusttunnel.service", "ready"])
                self.assertIn("recovery failed" if case == "unavailable" else "listeners ready", err)

    def test_no_restart_after_watchdog_or_final_check_failure(self):
        for case in ("watchdog", "late"):
            with self.subTest(case=case):
                self.vpn.write_text(self.original)
                log, _ = self.invoke(case)
                self.assertEqual(log.count("restart trusttunnel.service"), 1)
                self.assertIn("start tt-firewall-watch.service", log)
