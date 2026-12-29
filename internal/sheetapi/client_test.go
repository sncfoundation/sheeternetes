package sheetapi

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"
)

// Only a list is an answer: anything else must not look like an empty Pods tab.
func TestPodsNeedsAList(t *testing.T) {
	for name, tc := range map[string]struct {
		status int
		body   string
		ok     bool
	}{
		"empty tab":     {200, `{"items":[]}`, true},
		"one pod":       {200, `{"items":[{"name":"web-1"}]}`, true},
		"no items":      {200, `{}`, false},
		"null items":    {200, `{"items":null}`, false},
		"error":         {200, `{"error":"unauthorized"}`, false},
		"HTML with 200": {200, `<!DOCTYPE html><title>Sign in</title>`, false},
		"empty body":    {200, ``, false},
		"HTTP 500":      {500, `{"items":[]}`, false},
	} {
		t.Run(name, func(t *testing.T) {
			srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.WriteHeader(tc.status)
				_, _ = w.Write([]byte(tc.body))
			}))
			defer srv.Close()
			if _, err := New(srv.URL, "t").Pods(context.Background()); (err == nil) != tc.ok {
				t.Fatalf("ok = %v, want %v (err: %v)", err == nil, tc.ok, err)
			}
		})
	}
}
