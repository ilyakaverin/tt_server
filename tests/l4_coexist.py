"""Disposable Linux CI: official client and upstream relay carrier checks."""
import json
import os
from pathlib import Path
import subprocess
import time
import tempfile


def relay_test(front):
    repo = Path(os.environ["RELAY_SOURCE"])
    source = repo / "internal/server/caddy_test.go"
    data = source.read_text()
    # Keep upstream assertions. Bind its relay to the L4 backend and direct
    # only relay clients through the shared listener, leaving control direct.
    for old, new in [
        ("addresses := []string{freeAddress(t), freeAddress(t)}",
         'addresses := []string{freeAddress(t), "127.0.0.1:18444"}'),
        ('"https://" + addresses[1], &tls.Config',
         f'"https://127.0.0.1:{front}", &tls.Config'),
    ]:
        if data.count(old) != 1:
            raise RuntimeError("review upstream relay fixture")
        data = data.replace(old, new)
    overlay = Path("overlay.json").resolve()
    fixture = Path("relay_test.go").resolve()
    fixture.write_text(data)
    overlay.write_text(json.dumps({"Replace": {str(source): str(fixture)}}))
    env = dict(os.environ, TPROXY_CADDY_BIN=str(Path("caddy").resolve()))
    result = subprocess.run(
        ["go", "test", "-overlay", str(overlay), "-count=1", "-v",
         "-run", "^TestCaddyPublicParityAndCarriers$", "./internal/server"],
        cwd=repo, env=env, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, timeout=120)
    for line in result.stdout.splitlines():
        if "--- PASS:" in line or "--- FAIL:" in line:
            print(line)
    if result.returncode or "--- PASS: TestCaddyPublicParityAndCarriers " not in result.stdout:
        for line in result.stdout.splitlines():
            if "caddy_test.go:" in line:
                print(line.split("caddy_test.go:")[1].split(":")[0])
        raise RuntimeError("upstream relay tests failed or skipped")


def connected(proc, front):
    owned = set()
    for fd in Path(f"/proc/{proc.pid}/fd").iterdir():
        try:
            owned.add(os.readlink(fd))
        except FileNotFoundError:
            continue
    return any(row[2] == f"0100007F:{front:04X}" and row[3] == "01"
               and f"socket:[{row[9]}]" in owned
               for row in map(str.split, Path("/proc/net/tcp").read_text().splitlines()[1:]))


def check(front, password):
    cert = json.dumps(Path("vpn.test.crt").read_text())
    Path("client.toml").write_text(
        'vpn_mode="general"\nloglevel="info"\n'
        f'[endpoint]\nhostname="vpn.test"\naddresses=["127.0.0.1:{front}"]\n'
        f'username="fixture"\npassword="{password}"\ncertificate={cert}\n'
        'skip_verification=false\nupstream_protocol="http2"\nhas_ipv6=false\n'
        '[listener.socks]\naddress="127.0.0.1:11080"\n')
    with tempfile.TemporaryFile() as log, subprocess.Popen(
            [os.environ["TT_TEST_CLIENT"], "-c", "client.toml"],
            stdout=log, stderr=subprocess.STDOUT) as client:
        try:
            for _ in range(150):
                output = os.pread(log.fileno(), 131072, 0)
                if client.poll() is not None:
                    for marker in (b"Unexpected", b"certificate", b"listener", b"Failed to parse",
                                   b"Permission denied", b"Connection refused", b"handshake"):
                        if marker in output:
                            print("client diagnostic category:", marker.decode())
                    raise RuntimeError(f"official client exited {client.returncode}")
                if b"Successfully connected to endpoint" in output and connected(client, front):
                    break
                time.sleep(.1)
            else:
                raise TimeoutError("no client connection to L4")
            relay_test(front)
            if client.poll() is not None or not connected(client, front):
                raise RuntimeError("client disconnected")
            print("PASS: official Linux client connected before and after relay tests")
        finally:
            client.terminate()
