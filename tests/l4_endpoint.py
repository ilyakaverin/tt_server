"""GitHub runner only. Run after the synthetic Caddy test in its temporary dir."""
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import time


def sockets(port):
    return [line.split() for line in Path("/proc/net/tcp").read_text().splitlines()[1:]
            if line.split()[1].endswith(f":{port:04X}")]


def check(endpoint):
    port = 8443
    front = 19443
    addr = f"127.0.0.1:{port}"
    password = secrets.token_hex(24)
    from lib.caddy_endpoint import create
    create(Path.cwd(), "vpn.test", "fixture", password)
    Path("certs/cert.pem").write_bytes(Path("vpn.test.crt").read_bytes())
    Path("certs/key.pem").write_bytes(Path("vpn.test.key").read_bytes())
    config = json.loads(Path("test.json").read_text())
    server = config["apps"]["layer4"]["servers"]["test"]
    server["listen"] = [f"127.0.0.1:{front}"]
    route = server["routes"][1]
    route["handle"][0]["upstreams"][0]["dial"] = [addr]
    server["routes"] = [route, {"handle": [{"handler": "close"}]}]
    if "TT_TEST_CLIENT" in os.environ:
        server["routes"].insert(0, {"match": [{"tls": {"sni": ["proxy.example.com"]}}],
                                    "handle": [{"handler": "proxy", "upstreams": [
                                        {"dial": ["127.0.0.1:18444"]}]}]})
    Path("endpoint.json").write_text(json.dumps(config))
    # Use the same Go toolchain as the temporary Caddy build. No client modules.
    Path("probe.go").write_text(r'''package main
import (
    "context"
    "crypto/tls"
    "crypto/x509"
    "encoding/base64"
    "fmt"
    "net"
    "net/http"
    "os"
    "time"
)
func main() {
    cert, err := os.ReadFile("vpn.test.crt")
    if err != nil { panic(err) }
    roots := x509.NewCertPool()
    if !roots.AppendCertsFromPEM(cert) { panic("test CA") }
    var pass string
    if _, err := fmt.Scanln(&pass); err != nil { panic(err) }
    for i, want := range []int{200,407,407} {
        dialer := net.Dialer{LocalAddr: &net.TCPAddr{IP:net.ParseIP("127.0.0.2")}}
        transport := &http.Transport{
            ForceAttemptHTTP2:true,
            TLSClientConfig:&tls.Config{RootCAs:roots,ServerName:"vpn.test"},
            DialContext:func(ctx context.Context, network, addr string)(net.Conn,error){
                return dialer.DialContext(ctx,"tcp4",os.Args[1])
            },
        }
        client := http.Client{Transport:transport, Timeout:5*time.Second}
        req, err := http.NewRequest("CONNECT","https://vpn.test",nil)
        if err != nil { panic(err) }
        req.Host = "_check"
        if i == 1 { pass += "wrong" }
        if i != 2 {
            req.Header.Set("Proxy-Authorization","Basic "+base64.StdEncoding.EncodeToString([]byte("fixture:"+pass)))
        }
        resp, err := client.Do(req)
        if err != nil { panic(err) }
        fmt.Printf("case %d: %s %d\n",i,resp.Proto,resp.StatusCode)
        if resp.ProtoMajor != 2 || resp.StatusCode != want { panic("unexpected response") }
        resp.Body.Close()
        transport.CloseIdleConnections()
    }
}
''')
    subprocess.run(["go", "build", "-o", "probe", "probe.go"], check=True)
    if target := os.environ.get("TT_GATEWAY_DIR"):
        import shutil
        for name in ("probe", "caddy", "vpn.test.crt", "vpn.test.key"):
            shutil.copy(name, target)
    processes = []
    try:
        for args, listener in [([endpoint, "vpn.toml", "hosts.toml"], port),
                               (["./caddy", "run", "--config", "endpoint.json"], front)]:
            if sockets(listener):
                raise RuntimeError("test port occupied")
            proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            processes.append(proc)
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError(f"listener {listener} exited {proc.returncode}")
                if any(row[1].startswith("0100007F:") and row[3] == "0A"
                       for row in sockets(listener)):
                    break
                time.sleep(.05)
            else:
                raise TimeoutError(listener)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.bind(("127.0.0.1", port))
        subprocess.run(["./probe", f"127.0.0.1:{front}"], input=password+"\n",
                       text=True, timeout=20, check=True)
        from lib.caddy_health import check_tls
        from lib.endpoint_health import check_local_listener
        check_local_listener(processes[0].pid)
        check_tls("vpn.test", Path("vpn.test.crt").read_text(), front, cafile="vpn.test.crt")
        print("PASS: local listener, verified SNI, certificate and h2")
        # Inspect a live TLS connection. CONNECT _check streams have already closed.
        tls = ssl.create_default_context(cafile="vpn.test.crt")
        tls.set_alpn_protocols(["h2"])
        with socket.create_connection(("127.0.0.1", front), timeout=5,
                                      source_address=("127.0.0.2", 0)) as raw:
            with tls.wrap_socket(raw, server_hostname="vpn.test") as conn:
                peers = {row[2].split(":")[0] for row in sockets(port) if row[3] == "01"}
                if conn.selected_alpn_protocol() != "h2" or peers != {"0100007F"}:
                    raise RuntimeError(f"unexpected established peers: {peers}")
        print("PASS: HTTP/2 auth, UDP port free, endpoint peer is Caddy")
        if "TT_TEST_CLIENT" in os.environ:
            import l4_coexist
            l4_coexist.check(front, password)
    finally:
        for proc in reversed(processes):
            proc.terminate()
            proc.wait(timeout=5)
