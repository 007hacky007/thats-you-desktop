package pagehost

import (
	"io"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestDohLookupSkipsAServerThatCannotBeAsked(t *testing.T) {
	good := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		io.WriteString(w, `{"Status":0,"Answer":[{"type":1,"data":"192.0.2.7"}]}`)
	}))
	defer good.Close()
	old := dohServers
	defer func() { dohServers = old }()
	dohServers = []string{"https://127.0.0.1:1/dns-query", good.URL}
	if ip, err := dohLookup("x.example"); ip != "192.0.2.7" || err != nil {
		t.Fatalf("got %q, %v", ip, err)
	}
}
