// Compiled only inside the pinned upstream relay test package on the CI runner.
package server

import (
	"bytes"
	"crypto/tls"
	"crypto/x509"
	"net"
	"net/http"
	"os"
	"testing"
	"time"

	"github.com/gorilla/websocket"
	"github.com/telegramdesktop/tproxy-server/internal/config"
	"github.com/telegramdesktop/tproxy-server/internal/frame"
)

func TestRenewalContinuity(t *testing.T) {
	backend := startEchoBackend(t)
	app, _ := newConfiguredTestServer(t, backend, func(c *config.Config) {
		c.Profiles[0].CarrierMode = config.CarrierWebSocket
		// Upstream tests use 500 ms. Two periods must exceed the echo interval.
		c.Timeouts.LongPoll = config.Duration(10 * time.Second)
	})
	defer app.Shutdown()
	gateway := os.Getenv("TT_GATEWAY_TEST") == "1"
	address := "127.0.0.1:18080"
	if gateway {
		address = "127.0.0.1:8080"
	}
	listener, err := net.Listen("tcp", address)
	if err != nil {
		t.Fatal(err)
	}
	mux := http.NewServeMux()
	mux.Handle("/api/", app.Handler())
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte("relay-ok"))
	})
	server := http.Server{Handler: mux, ReadHeaderTimeout: 3 * time.Second}
	go server.Serve(listener)
	defer server.Close()

	pem, err := os.ReadFile("relay-root.pem")
	roots := x509.NewCertPool()
	if err != nil || !roots.AppendCertsFromPEM(pem) {
		t.Fatal("missing relay CA")
	}
	tlsConfig := &tls.Config{RootCAs: roots, ServerName: testHost, MinVersion: tls.VersionTLS12}
	client := &http.Client{Transport: &http.Transport{TLSClientConfig: tlsConfig, DisableKeepAlives: true}, Timeout: 4 * time.Second}
	const base = "https://" + testHost
	bootstrap, err := app.manager.IssueBootstrap(&app.config.Profiles[0], "127.0.0.1")
	if err != nil {
		t.Fatal(err)
	}
	created := perform(t, client, apiRequest(t, "POST", base+"/api/v1/session", bootstrap, frame.Encode(frame.Hello, 0, []byte{1})))
	_ = readResponse(t, created)
	token := created.Header.Get("X-Session-Token")
	if created.StatusCode != 200 || token == "" {
		t.Fatal("relay session creation failed")
	}
	protocol := webSocketProtocolPrefix + token
	dialer := websocket.Dialer{TLSClientConfig: tlsConfig, Subprotocols: []string{protocol}, HandshakeTimeout: 4 * time.Second}
	ws, _, err := dialer.Dial("wss://"+testHost+"/api/v1/ws", nil)
	if err != nil || ws.Subprotocol() != protocol {
		t.Fatal("relay upgrade failed")
	}
	defer ws.Close()

	var first []byte
	for i := 0; i < 180; i++ {
		res := perform(t, client, request(t, "GET", base+"/", nil, ""))
		if res.StatusCode != 200 || string(readResponse(t, res)) != "relay-ok" {
			t.Fatal("HTTPS check failed")
		}
		leaf := res.TLS.PeerCertificates[0].Raw
		payload := []byte{byte(i), 42}
		msg := frame.Encode(frame.Data, 17, payload)
		if i == 0 {
			first = leaf
			msg = append(frame.Encode(frame.Open, 17, nil), msg...)
		}
		ws.SetWriteDeadline(time.Now().Add(4 * time.Second))
		if err := ws.WriteMessage(websocket.BinaryMessage, msg); err != nil {
			t.Fatal(err)
		}
		ws.SetReadDeadline(time.Now().Add(4 * time.Second))
		var echo []byte
		for len(echo) < len(payload) {
			_, data, err := ws.ReadMessage()
			if err != nil {
				t.Fatal(err)
			}
			frames, err := frame.ParseAll(data, frame.MaxPayload)
			if err != nil {
				t.Fatal(err)
			}
			for _, f := range frames {
				if f.Type == frame.Data && f.StreamID == 17 {
					echo = append(echo, f.Payload...)
				}
			}
		}
		if !bytes.Equal(echo, payload) {
			t.Fatal("wrong echo")
		}
		if i == 0 {
			t.Log("RELAY READY")
		}
		if _, err := os.Stat("checked"); gateway && err == nil && i > 0 {
			t.Logf("PASS: shared gateway, %d echoes on one WebSocket", i+1)
			return
		}
		if _, err := os.Stat("vpn-renewed"); err == nil && !bytes.Equal(first, leaf) {
			t.Logf("PASS: relay certificate rotated, %d HTTPS checks and echoes on one WebSocket", i+1)
			return
		}
		time.Sleep(time.Second)
	}
	t.Fatal("did not observe both renewals")
}
