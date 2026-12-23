import io
import ssl
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from lib import caddy_health, doctor, endpoint_health


class Diagnostics(unittest.TestCase):
    def test_listener(self):
        tcp = 'tcp LISTEN 0 128 127.0.0.1:8443 *:* users:(("endpoint",pid=12,fd=8))'
        udp = 'udp UNCONN 0 0 127.0.0.1:8443 *:* users:(("endpoint",pid=12,fd=9))'
        with patch.object(endpoint_health.subprocess, "check_output") as output:
            output.return_value = tcp
            endpoint_health.check_local_listener("12")
            for rows in ("", tcp.replace("127.0.0.1", "*"), tcp.replace("pid=12", "pid=123"),
                         tcp + "\n" + udp, tcp + "\n" + tcp):
                output.return_value = rows
                with self.assertRaises(ValueError):
                    endpoint_health.check_local_listener("12")

    def test_standalone_still_needs_udp(self):
        with patch.object(endpoint_health, "managed_port", return_value=443), \
                patch.object(endpoint_health.subprocess, "check_output",
                             side_effect=["12", "pid=12,", ""]):
            with self.assertRaisesRegex(ValueError, "missing endpoint listener"):
                endpoint_health.listeners()

    def test_tls_rejects_mismatch_and_wrong_alpn(self):
        pem = ssl.DER_cert_to_PEM_cert(b"fixture")
        with patch.object(caddy_health.socket, "create_connection"), \
                patch.object(ssl, "create_default_context") as factory:
            conn = factory.return_value.wrap_socket.return_value.__enter__.return_value
            conn.selected_alpn_protocol.return_value = "http/1.1"
            with self.assertRaisesRegex(ValueError, "HTTP/2"):
                caddy_health.check_tls("vpn.test", pem, 443)
            conn.selected_alpn_protocol.return_value = "h2"
            conn.getpeercert.return_value = b"different"
            with self.assertRaisesRegex(ValueError, "leaf differs"):
                caddy_health.check_tls("vpn.test", pem, 443)

    def test_status_distinguishes_local_and_external(self):
        with patch.object(caddy_health, "managed_port", return_value=8443), \
                patch.object(caddy_health, "listeners"), \
                patch.object(caddy_health, "route", side_effect=TimeoutError), \
                patch.object(caddy_health.subprocess, "run") as run, \
                redirect_stdout(io.StringIO()) as out:
            run.return_value.stdout = "active"
            caddy_health.status()
            self.assertIn("127.0.0.1:8443: OK", out.getvalue())
            self.assertIn("not verified", out.getvalue())
            self.assertIn(caddy_health.EXTERNAL, out.getvalue())
            self.assertNotIn("nginx", out.getvalue())

    def test_doctor_fails_on_broken_route_without_nginx(self):
        with patch.object(Path, "read_text", return_value='{"interface":"eth0","addresses":[],"port":8443}'), \
                patch.object(doctor.subprocess, "check_output", return_value="991"), \
                patch.object(doctor.subprocess, "run") as run, \
                patch.object(doctor, "route", side_effect=ValueError("TLS mismatch")), \
                redirect_stdout(io.StringIO()) as out:
            for name in ("check_network", "checked_vpn", "check_identity", "check_timer",
                         "check_refresh", "check", "validate", "listeners", "certificate_matches"):
                self.enterContext(patch.object(doctor, name))
            self.assertEqual(doctor.main(), 1)
            self.assertIn("TLS mismatch", out.getvalue())
            self.assertEqual(out.getvalue().count("FAIL:"), 1)
            run.assert_not_called()
