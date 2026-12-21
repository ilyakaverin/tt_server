"""Loopback SNI smoke test for an isolated Linux runner with Go and OpenSSL."""
import asyncio
import json
import os
from pathlib import Path
import ssl
import sys
import subprocess
import tempfile


def build():
    Path("main.go").write_text("""package main
import (
    caddycmd "github.com/caddyserver/caddy/v2/cmd"
    _ "github.com/caddyserver/caddy/v2/modules/standard"
    _ "github.com/mholt/caddy-l4"
)
func main() { caddycmd.Main() }
""")
    subprocess.run(["go", "mod", "init", "example.invalid/l4test"], check=True)
    subprocess.run(["go", "get", "github.com/caddyserver/caddy/v2@v2.11.4",
                    "github.com/mholt/caddy-l4@v0.1.2"], check=True)
    subprocess.run(["go", "mod", "tidy"], check=True)
    subprocess.run(["go", "mod", "verify"], check=True)
    subprocess.run(["go", "build", "-trimpath", "-o", "caddy", "."], check=True)


async def test():
    host = "127.0.0.1"
    names = ("relay.test", "vpn.test")
    seen = []
    servers = []
    routes = []
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.set_alpn_protocols(["h2"])
    for name in names:
        cert, key = name + ".crt", name + ".key"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "ec",
                        "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes",
                        "-days", "1", "-subj", "/CN=" + name, "-addext",
                        "subjectAltName=DNS:" + name, "-out", cert, "-keyout", key],
                       check=True)
        client.load_verify_locations(cert)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        tls.set_alpn_protocols(["h2"])

        def track(sock, sni, context, domain=name):
            seen.append((domain, sni))

        tls.sni_callback = track

        async def backend(reader, writer, domain=name):
            try:
                writer.write(domain.encode())
                await writer.drain()
            finally:
                writer.close()

        server = await asyncio.start_server(backend, host, 0, ssl=tls)
        servers.append(server)
        port = server.sockets[0].getsockname()[1]
        routes.append({"match": [{"tls": {"sni": [name]}}],
                       "handle": [{"handler": "proxy", "upstreams": [
                           {"dial": [f"{host}:{port}"]}]}]})
    routes.append({"handle": [{"handler": "close"}]})
    reserve = await asyncio.start_server(backend, host, 0)
    front = reserve.sockets[0].getsockname()[1]
    reserve.close()
    config = {"admin": {"disabled": True}, "apps": {"layer4": {"servers": {
        "test": {"listen": [f"{host}:{front}"], "routes": routes}}}}}
    Path("test.json").write_text(json.dumps(config))
    proc = await asyncio.create_subprocess_exec("./caddy", "run", "--config", "test.json")
    try:
        for _ in range(100):
            if proc.returncode is not None:
                raise RuntimeError("Caddy exited")
            try:
                _, writer = await asyncio.open_connection(host, front)
                writer.close()
                break
            except ConnectionRefusedError:
                await asyncio.sleep(.05)
        for name in names:
            reader, writer = await asyncio.open_connection(
                host, front, ssl=client, server_hostname=name)
            if (writer.get_extra_info("ssl_object").selected_alpn_protocol() != "h2"
                    or await reader.readexactly(len(name)) != name.encode()):
                raise RuntimeError(name)
            writer.close()
            await writer.wait_closed()
        for name in ("unknown.test", None):
            buf = ssl.MemoryBIO()
            session = client.wrap_bio(ssl.MemoryBIO(), buf, server_hostname=name)
            try:
                session.do_handshake()
            except ssl.SSLWantReadError:
                pass
            reader, writer = await asyncio.open_connection(host, front)
            try:
                writer.write(buf.read())
                if await reader.read(1):
                    raise RuntimeError("unexpected reply")
            except ConnectionResetError:
                pass
            finally:
                writer.close()
        if seen != [(n, n) for n in names]:
            raise RuntimeError(seen)
        print("PASS: TLS passthrough, h2 ALPN, unknown and absent SNI rejected")
    finally:
        if proc.returncode is None:
            proc.terminate()
        await proc.wait()
        for server in servers:
            server.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "src"
        source.mkdir()
        os.chdir(source)
        os.environ.update(HOME=work, XDG_CONFIG_HOME=work, XDG_DATA_HOME=work)
        build()
        asyncio.run(asyncio.wait_for(test(), 20))
        if "TT_TEST_ENDPOINT" in os.environ:
            sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
            from l4_endpoint import check
            check(os.environ["TT_TEST_ENDPOINT"])
