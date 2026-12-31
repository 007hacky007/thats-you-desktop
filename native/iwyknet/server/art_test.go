package server_test

import (
	"bytes"
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"iwyknet/client"
	"iwyknet/server"
)

func writePack(t *testing.T, n int) (string, []byte) {
	t.Helper()
	body := make([]byte, n)
	rand.Read(body)
	data := append([]byte("IWYKART1"), body...)
	path := filepath.Join(t.TempDir(), "PhoneArt.pack")
	if err := os.WriteFile(path, data, 0o600); err != nil {
		t.Fatal(err)
	}
	return path, data
}

func setArt(t *testing.T, s *server.Server, n int) []byte {
	t.Helper()
	path, data := writePack(t, n)
	a, err := server.LoadArt(path)
	if err != nil {
		t.Fatal(err)
	}
	s.SetArt(a)
	return data
}

// artReader is a phone that asks for the art. It collects frames on the reading goroutine,
// so a blocking `each` stops the reading and fills the receive window.
type artReader struct {
	c      *client.Client
	texts  chan string
	bytes  chan []byte
	header string
}

func askForArt(t *testing.T, s *server.Server, token string, each func()) *artReader {
	t.Helper()
	r := &artReader{texts: make(chan string, 16), bytes: make(chan []byte, 4096)}
	r.c = dial(t, s, client.Options{PingInterval: -1, Raw: func(text bool, b []byte) {
		if text {
			r.texts <- string(b)
			return
		}
		if each != nil {
			each()
		}
		r.bytes <- append([]byte(nil), b...)
	}})
	if err := r.c.SendText([]byte(`{"t":"art","token":"` + token + `"}`)); err != nil {
		t.Fatal(err)
	}
	return r
}

func (r *artReader) readHeader(t *testing.T) string {
	t.Helper()
	select {
	case h := <-r.texts:
		return h
	case <-r.c.Done():
		t.Fatal("closed without an answer")
	case <-time.After(10 * time.Second):
		t.Fatal("no answer")
	}
	return ""
}

func (r *artReader) readAll(t *testing.T, size int) []byte {
	t.Helper()
	var got []byte
	timeout := time.After(30 * time.Second)
	for len(got) < size {
		select {
		case b := <-r.bytes:
			if len(b) == 0 || len(b) > server.Chunk {
				t.Fatalf("frame of %d bytes", len(b))
			}
			got = append(got, b...)
		case <-timeout:
			t.Fatalf("got %d of %d bytes", len(got), size)
		}
	}
	return got
}

func TestArtDownload(t *testing.T) {
	s := startServer(t, nil)
	e := collect(t, s)
	want := setArt(t, s, 300000)
	r := askForArt(t, s, params(t, s).Token, nil)
	sum := sha256.Sum256(want)
	header := fmt.Sprintf(`{"t":"art","size":%d,"version":"%s"}`, len(want), hex.EncodeToString(sum[:])[:16])
	if h := r.readHeader(t); h != header {
		t.Fatalf("header %s, want %s", h, header)
	}
	if !bytes.Equal(r.readAll(t, len(want)), want) {
		t.Fatal("the art arrived changed")
	}
	r.c.Close()
	time.Sleep(200 * time.Millisecond)
	if evs := e.snapshot(); len(evs) != 0 {
		t.Fatalf("the game saw the download: %s", describe(evs))
	}
}

func TestArtNeedsTheToken(t *testing.T) {
	s := startServer(t, nil)
	setArt(t, s, 1000)
	r := askForArt(t, s, "WrongToken123456", nil)
	waitClosed(t, r.c, 5*time.Second)
	if len(r.texts) != 0 || len(r.bytes) != 0 {
		t.Fatal("answered a wrong token")
	}
}

func TestArtWithoutPack(t *testing.T) {
	s := startServer(t, nil)
	r := askForArt(t, s, params(t, s).Token, nil)
	if h := r.readHeader(t); h != `{"t":"none"}` {
		t.Fatalf("answer %s", h)
	}
}

func TestSlowArtDownloadIsNotCut(t *testing.T) {
	s := startServer(t, func(c *server.Config) {
		c.StunTimeout, c.HelloTimeout, c.ArtStall = 300*time.Millisecond, 300*time.Millisecond, 500*time.Millisecond
	})
	want := setArt(t, s, 5<<20) // more than the send and receive buffers hold
	start := time.Now()
	r := askForArt(t, s, params(t, s).Token, func() { time.Sleep(5 * time.Millisecond) })
	r.readHeader(t)
	if !bytes.Equal(r.readAll(t, len(want)), want) {
		t.Fatal("the art arrived changed")
	}
	if d := time.Since(start); d < time.Second {
		t.Fatalf("the reader was not slow: %v", d)
	}
}

func TestStalledArtDownloadIsClosed(t *testing.T) {
	s := startServer(t, func(c *server.Config) { c.ArtStall = 200 * time.Millisecond })
	setArt(t, s, 5<<20)
	stop := make(chan struct{})
	r := askForArt(t, s, params(t, s).Token, func() { <-stop })
	r.readHeader(t)
	deadline := time.Now().Add(5 * time.Second)
	for s.ArtPeers() != 0 {
		if time.Now().After(deadline) {
			t.Fatal("a stalled download was not closed")
		}
		time.Sleep(20 * time.Millisecond)
	}
	close(stop)
}

func TestTooManyArtDownloadsAreRefused(t *testing.T) {
	s := startServer(t, nil)
	setArt(t, s, 1000)
	token := params(t, s).Token
	for range server.MaxArt {
		askForArt(t, s, token, nil).readHeader(t)
	}
	r := askForArt(t, s, token, nil)
	waitClosed(t, r.c, 5*time.Second)
	if len(r.texts) != 0 {
		t.Fatal("one download too many was answered")
	}
}

func TestSixPhonesDownloadAtOnce(t *testing.T) {
	s := startServer(t, nil)
	want := setArt(t, s, 2<<20)
	token := params(t, s).Token
	var rs []*artReader
	for range 6 {
		rs = append(rs, askForArt(t, s, token, nil))
	}
	for i, r := range rs {
		r.readHeader(t)
		if !bytes.Equal(r.readAll(t, len(want)), want) {
			t.Fatalf("phone %d got other bytes", i)
		}
	}
}

func TestLoadArtRefusesOtherFiles(t *testing.T) {
	dir := t.TempDir()
	foreign := filepath.Join(dir, "x")
	os.WriteFile(foreign, []byte("something else entirely"), 0o600)
	for _, p := range []string{filepath.Join(dir, "missing"), foreign, dir} {
		if _, err := server.LoadArt(p); !errors.Is(err, server.ErrArg) {
			t.Errorf("%s: %v", p, err)
		}
	}
}

func TestJoinURLWithArt(t *testing.T) {
	s := startServer(t, nil)
	before, err := s.JoinURL(testBase)
	if err != nil || strings.Contains(before, "&a=") {
		t.Fatalf("without art: %s %v", before, err)
	}
	s.SetArt(&server.Art{Data: []byte("IWYKART1"), Version: "0123456789abcdef"})
	if u, err := s.JoinURL(testBase); err != nil || u != before+"&a=0123456789abcdef" {
		t.Fatalf("with art: %s %v", u, err)
	}
	s.SetArt(nil)
	if u, _ := s.JoinURL(testBase); u != before {
		t.Fatalf("after removing the art: %s", u)
	}
}

func TestClientClosesWhileSending(t *testing.T) {
	s := startServer(t, nil)
	setArt(t, s, 5<<20)
	r := askForArt(t, s, params(t, s).Token, nil)
	r.readHeader(t)
	r.c.Close()
	deadline := time.Now().Add(10 * time.Second)
	for s.ArtPeers() != 0 {
		if time.Now().After(deadline) {
			t.Fatal("the server kept the download of a phone that left")
		}
		time.Sleep(20 * time.Millisecond)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if _, err := client.Dial(ctx, params(t, s), client.Options{PingInterval: -1}); err != nil {
		t.Fatal(err)
	}
}

func TestArtDoesNotUsePlayerPlaces(t *testing.T) {
	s := startServer(t, nil)
	e := collect(t, s)
	want := setArt(t, s, 1000)
	token := params(t, s).Token
	for range server.MaxSessions {
		r := askForArt(t, s, token, nil)
		r.readHeader(t)
		r.readAll(t, len(want))
		r.c.Close()
	}
	deadline := time.Now().Add(5 * time.Second)
	for s.ArtPeers() != 0 && time.Now().Before(deadline) {
		time.Sleep(20 * time.Millisecond)
	}
	if pending, addresses := s.PendingPeers(); pending != 0 || addresses != 0 || s.ArtPeers() != 0 {
		t.Fatalf("left over: pending=%d addresses=%d art=%d", pending, addresses, s.ArtPeers())
	}
	joinOne(t, s, e, "player")
}
