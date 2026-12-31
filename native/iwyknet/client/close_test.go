package client

import (
	"context"
	"path/filepath"
	"testing"
	"time"

	"github.com/pion/webrtc/v4"

	"iwyknet/server"
)

// A program that exits right after Close (iwykbot does) must have said goodbye by then, or the
// game keeps the session until the ICE timeout.
func TestCloseReturnsWhenTheConnectionIsClosed(t *testing.T) {
	s, err := server.Start(server.Config{LANIP: "127.0.0.1", CertPath: filepath.Join(t.TempDir(), "c.pem"), LogLevel: server.LogOff})
	if err != nil {
		t.Fatal(err)
	}
	defer s.Stop()
	u, err := s.JoinURL("https://example.invalid/")
	if err != nil {
		t.Fatal(err)
	}
	_, p, err := ParseJoinURL(u)
	if err != nil {
		t.Fatal(err)
	}
	for i := range 10 {
		ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		c, err := Dial(ctx, p, Options{PingInterval: -1})
		cancel()
		if err != nil {
			t.Fatal(err)
		}
		c.Hello("dev")
		c.shutdown("closing in the background")
		time.Sleep(time.Duration(i) * 100 * time.Microsecond) // let that get somewhere
		c.Close()
		if st := c.pc.ConnectionState(); st != webrtc.PeerConnectionStateClosed {
			t.Fatalf("round %d: Close returned while the connection was %s", i, st)
		}
	}
}
