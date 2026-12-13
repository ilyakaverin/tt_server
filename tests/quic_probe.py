"""Measure bidirectional QUIC silence before the delayed test origin responds."""
from pathlib import Path
import select
import socket
import subprocess
import sys
import time


def idle_before_reply(started, released, packets, timeout):
    if not any(t <= started for t in packets):
        raise ValueError("no handshake traffic before the origin request")
    last = max(t for t in packets if t <= released)
    idle = released - max(started, last)
    if idle <= timeout:
        raise ValueError(f"only {idle:.3f}s silent before reply, need >{timeout}s")
    return idle


def probe(address, timeout, source_port=0):
    # curl talks to a loopback socket. The connected upstream socket preserves
    # one source tuple in the client namespace for the entire delayed request.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as local, \
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as upstream:
        local.bind(("127.0.0.1", 0))
        upstream.bind(("0.0.0.0", source_port))
        upstream.connect((address, 18443))
        command = [
            "curl", "-q", "--noproxy", "*", "--http3-only", "--connect-to",
            f"localhost:18443:127.0.0.1:{local.getsockname()[1]}",
            "--cacert", "cert.pem", "--max-time", "12", "-fsS",
            "-w", " %{http_version}", "https://localhost:18443/8",
        ]
        packets = []
        client = None
        with subprocess.Popen(command, stdout=subprocess.PIPE) as curl:
            while curl.poll() is None:
                ready, _, _ = select.select([local, upstream], [], [], 0.05)
                for sock in ready:
                    data, peer = sock.recvfrom(65535)
                    packets.append(time.monotonic())
                    if sock is local:
                        if client is not None and client != peer:
                            raise ValueError("unexpected client tuple change")
                        client = peer
                        upstream.send(data)
                    else:
                        local.sendto(data, client)
            body = curl.stdout.read()
    if curl.returncode == 0 and body != b"ok 3":
        raise ValueError("expected HTTP/3 response from test origin")
    if curl.returncode not in (0, 28):
        raise ValueError(f"unexpected curl exit {curl.returncode}")
    started, released = map(float, Path("origin.times").read_text().split())
    idle = idle_before_reply(started, released, packets, timeout)
    print(f"Observed {idle:.3f}s of QUIC silence before origin reply", flush=True)
    return curl.returncode


if __name__ == "__main__":
    sys.exit(probe(sys.argv[1], int(sys.argv[2]), *map(int, sys.argv[3:])))
