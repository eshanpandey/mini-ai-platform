package main

import (
	"net/http"
	"net/http/httptest"
	"sync"
	"testing"
	"time"
)

func TestLimiterRefill(t *testing.T) {
	now := time.Unix(0, 0)
	l := newLimiter(1, 2) // 1 token/s, bucket of 2
	l.now = func() time.Time { return now }

	for i := 0; i < 2; i++ {
		if ok, _ := l.allow("a"); !ok {
			t.Fatalf("burst request %d rejected", i)
		}
	}
	if ok, wait := l.allow("a"); ok || wait <= 0 {
		t.Fatalf("3rd request should be limited with a wait, got ok=%v wait=%v", ok, wait)
	}
	if ok, _ := l.allow("b"); !ok {
		t.Fatal("other client should have its own bucket")
	}
	now = now.Add(time.Second)
	if ok, _ := l.allow("a"); !ok {
		t.Fatal("bucket should refill after 1s")
	}
}

// With 1 slot and a queue of 1: the 1st request runs, the 2nd waits, the 3rd gets 503.
func TestQueueBackpressure(t *testing.T) {
	release := make(chan struct{})
	started := make(chan struct{}, 3)
	slow := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		started <- struct{}{}
		<-release
	})
	g := newGateway(config{Rate: 100, Burst: 100, MaxInflight: 1, MaxQueue: 1, QueueTimeout: 5 * time.Second}, slow)

	codes := make([]int, 2)
	var wg sync.WaitGroup
	for i := 0; i < 2; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			rec := httptest.NewRecorder()
			g.ServeHTTP(rec, httptest.NewRequest("POST", "/v1/chat/completions", nil))
			codes[i] = rec.Code
		}(i)
		if i == 0 {
			<-started // first one holds the slot
		}
	}
	// wait until the 2nd is queued
	for g.queued.Load() != 1 {
		time.Sleep(time.Millisecond)
	}
	rec := httptest.NewRecorder()
	g.ServeHTTP(rec, httptest.NewRequest("POST", "/", nil))
	if rec.Code != http.StatusServiceUnavailable {
		t.Fatalf("3rd request: want 503, got %d", rec.Code)
	}
	close(release)
	wg.Wait()
	for i, c := range codes {
		if c != http.StatusOK {
			t.Fatalf("request %d: want 200, got %d", i, c)
		}
	}
}
