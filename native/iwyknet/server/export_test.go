package server

// Counters for the tests in package server_test.

func (s *Server) ArtPeers() int {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.artPeers
}

func (s *Server) PendingPeers() (total, addresses int) {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.pending, len(s.pendIP)
}
