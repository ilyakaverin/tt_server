"""Isolated origin and official SOCKS client checks. No default route or Internet access."""
import json
from pathlib import Path
import secrets
import socket
import struct
import sys
import time

FRONT = "192.0.2.1"
ORIGIN = "192.0.0.9"
EGRESS = "198.51.100.1"
QUESTION = b"\x04exit\x04test\x00\x00\x01\x00\x01"


def prepare():
    from lib.caddy_endpoint import create
    from lib.caddy_routes import render
    password = secrets.token_hex(24)
    create(Path.cwd(), "vpn.test", "fixture", password)
    Path("certs/cert.pem").write_bytes(Path("vpn.test.crt").read_bytes())
    Path("certs/key.pem").write_bytes(Path("vpn.test.key").read_bytes())
    Path("password").write_text(password + "\n")
    cert = json.dumps(Path("certs/cert.pem").read_text())
    Path("client.toml").write_text(
        'vpn_mode="general"\nloglevel="info"\n'
        f'[endpoint]\nhostname="vpn.test"\naddresses=["{FRONT}:443"]\n'
        f'username="fixture"\npassword="{password}"\ncertificate={cert}\n'
        'skip_verification=false\nupstream_protocol="http2"\nhas_ipv6=false\n'
        '[listener.socks]\naddress="127.0.0.1:11080"\n')
    config = render("proxy.example.com", "vpn.test")
    site = "https://proxy.example.com:8444 {"
    assert config.count(site) == 1
    Path("Caddyfile").write_text(config.replace(site, site + "\n\ttls relay-root.pem relay.key"))


def origin():
    with socket.socket() as tcp, socket.socket(type=socket.SOCK_DGRAM) as udp, \
            socket.socket(type=socket.SOCK_DGRAM) as dns:
        tcp.bind((ORIGIN, 9000))
        tcp.listen()
        udp.bind((ORIGIN, 9001))
        dns.bind((ORIGIN, 53))
        Path("origin-ready").touch()
        conn, peer = tcp.accept()
        with conn:
            assert peer[0] == EGRESS
            assert conn.recv(4, socket.MSG_WAITALL) == b"peer"
            conn.sendall(peer[0].encode())
        data, peer = udp.recvfrom(1024)
        assert peer[0] == EGRESS
        udp.sendto(data, peer)
        data, peer = dns.recvfrom(1024)
        assert peer[0] == EGRESS and data[12:] == QUESTION
        answer = data[:2] + bytes.fromhex("81800001000100000000") + QUESTION
        answer += bytes.fromhex("c00c000100010000003c0004") + socket.inet_aton(EGRESS)
        dns.sendto(answer, peer)


def socks(command, host, port):
    sock = socket.create_connection(("127.0.0.1", 11080), timeout=8)
    sock.sendall(b"\x05\x01\x00")
    assert sock.recv(2, socket.MSG_WAITALL) == b"\x05\x00"
    sock.sendall(bytes([5, command, 0, 1]) + socket.inet_aton(host) + struct.pack("!H", port))
    reply = sock.recv(10, socket.MSG_WAITALL)
    assert len(reply) == 10 and reply[:4] == b"\x05\x00\x00\x01", reply[:4]
    return sock, int.from_bytes(reply[-2:], "big")


def client():
    with socket.create_connection((FRONT, 443), timeout=3):
        pass
    for port in (8080, 8443, 8444):
        try:
            socket.create_connection((FRONT, port), timeout=2).close()
        except ConnectionRefusedError:
            continue
        raise AssertionError(f"exposed TCP {port}")
    print("PASS: external client reaches 443, refused on 8080/8443/8444")
    for _ in range(150):
        if b"Successfully connected to endpoint" in Path("client.log").read_bytes():
            break
        time.sleep(.1)
    else:
        raise TimeoutError("official client connection")
    tcp, _ = socks(1, ORIGIN, 9000)
    with tcp:
        tcp.sendall(b"peer")
        assert tcp.recv(len(EGRESS), socket.MSG_WAITALL) == EGRESS.encode()
    print("PASS: TCP origin observed VPN egress address")
    with socket.socket(type=socket.SOCK_DGRAM) as udp:
        udp.bind(("127.0.0.1", 0))
        udp.settimeout(8)
        control, port = socks(3, *udp.getsockname())
        with control:
            nonce = secrets.token_bytes(16)
            query = nonce[:2] + bytes.fromhex("01000001000000000000") + QUESTION
            for dest, payload in ((9001, nonce), (53, query)):
                header = bytes([0, 0, 0, 1]) + socket.inet_aton(ORIGIN) + struct.pack("!H", dest)
                udp.sendto(header + payload, ("127.0.0.1", port))
                reply = udp.recv(2048)
                assert reply[:10] == header
                if dest == 9001:
                    assert reply[10:] == nonce
                    print("PASS: UDP echo through HTTP/2 VPN")
                else:
                    assert reply[10:12] == nonce[:2] and reply[-4:] == socket.inet_aton(EGRESS)
                    print("PASS: DNS over UDP through VPN to isolated resolver")


if __name__ == "__main__":
    {"prepare": prepare, "origin": origin, "client": client}[sys.argv[1]]()
