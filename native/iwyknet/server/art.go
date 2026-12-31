package server

import (
	"bytes"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"time"
)

// The public phone page has no game art. It opens a short connection of its own and asks for the
// art pack (built by pipeline/art_pack.py) before it says hello on another one:
//
//	phone: {"t":"art","token":"<QR token>"}
//	game:  {"t":"art","size":<bytes>,"version":"<16 hex>"}, then the pack as binary frames,
//	       or {"t":"none"} when the game has no pack
//
// The phone closes the connection. The host never sees any of it.

const artMagic = "IWYKART1"

// Art is a loaded art pack.
type Art struct {
	Data    []byte
	Version string // first 16 hex digits of the SHA-256 of Data
}

// LoadArt reads an art pack. Every error wraps ErrArg.
func LoadArt(path string) (*Art, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, fmt.Errorf("%w: art pack: %v", ErrArg, err)
	}
	if !bytes.HasPrefix(data, []byte(artMagic)) {
		return nil, fmt.Errorf("%w: %s is not an art pack", ErrArg, path)
	}
	sum := sha256.Sum256(data)
	return &Art{Data: data, Version: hex.EncodeToString(sum[:])[:16]}, nil
}

// SetArt sets the pack sent to phones that ask for it (nil = none). JoinURL carries its version.
func (s *Server) SetArt(a *Art) {
	s.mu.Lock()
	s.art = a
	s.mu.Unlock()
}

func (s *Server) currentArt() *Art {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.art
}

// isArtRequest reports whether the first frame of a peer asks for the art with the right token.
func isArtRequest(frame []byte, token string) bool {
	if len(frame) > MaxHello {
		return false
	}
	var m struct {
		T     string `json:"t"`
		Token string `json:"token"`
	}
	return json.Unmarshal(frame, &m) == nil && m.T == "art" &&
		subtle.ConstantTimeCompare([]byte(m.Token), []byte(token)) == 1
}

// acceptArt turns a pending peer into an art download; false when there are too many.
func (s *Server) acceptArt(p *peer) bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.stopped || s.byUfrag[p.remoteUfrag] != p || s.artPeers >= MaxArt {
		return false
	}
	s.artPeers++
	p.art = true
	s.unpend(p)
	return true
}

func (p *peer) onArtRequest() {
	p.mu.Lock()
	if p.state != stPending {
		p.mu.Unlock()
		return
	}
	if !p.s.acceptArt(p) {
		p.mu.Unlock()
		p.s.logf(LogWarn, "peer %s: art refused, %d downloads open", p.firstAddr, MaxArt)
		p.finish(CloseProtocol, "")
		return
	}
	p.state = stArt
	p.mu.Unlock()
	go p.sendArt(p.s.currentArt())
}

// sendArt sends the answer and the pack, then waits for the phone to close the connection. The
// phone may be as slow as it likes; it is closed when nothing has arrived there for ArtStall.
func (p *peer) sendArt(a *Art) {
	s := p.s
	defer p.finish(CloseHost, "")
	header, data := `{"t":"none"}`, []byte(nil)
	if a != nil {
		header, data = fmt.Sprintf(`{"t":"art","size":%d,"version":"%s"}`, len(a.Data), a.Version), a.Data
	}
	if p.sendRaw([][]byte{[]byte(header)}, true) != nil {
		return
	}
	size, sent, arrived, done := len(data), 0, 0, false
	progress := time.Now()
	for {
		for sent < size && p.buffered() < artBuffer {
			n := min(Chunk, size-sent)
			if p.sendRaw([][]byte{data[sent : sent+n]}, false) != nil {
				return
			}
			sent += n
		}
		if now := sent - p.buffered(); now > arrived {
			arrived, progress = now, time.Now()
		}
		if !done && a != nil && arrived == size {
			done = true
			s.logf(LogInfo, "%s: sent the phone art", p.label())
		}
		select {
		case <-p.closedCh:
			return
		case <-time.After(10 * time.Millisecond):
		}
		if time.Since(progress) > s.cfg.ArtStall {
			if !done && a != nil {
				s.logf(LogInfo, "%s: art download stalled at %d of %d bytes", p.label(), max(arrived, 0), size)
			}
			return
		}
	}
}
