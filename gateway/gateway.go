package main

import (
	"fmt"
	"net"
	"net/http"
	"strings"
	"sync/atomic"
	"time"
)

type gateway struct {
	cfg     config
	next    http.Handler
	limiter *limiter
	slots   chan struct{} // buffered channel used as a semaphore: one entry per running request
	queued  atomic.Int64  // requests waiting for a slot
	metrics *metrics
}

func newGateway(cfg config, next http.Handler) *gateway {
	g := &gateway{
		cfg:     cfg,
		next:    next,
		limiter: newLimiter(cfg.Rate, cfg.Burst),
		slots:   make(chan struct{}, cfg.MaxInflight),
	}
	g.metrics = &metrics{g: g}
	return g
}

func (g *gateway) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	start := time.Now()
	g.metrics.requests.Add(1)

	// 1. Rate limit per client.
	if ok, wait := g.limiter.allow(clientKey(r)); !ok {
		g.metrics.rateLimited.Add(1)
		w.Header().Set("Retry-After", strconv1(wait))
		http.Error(w, "rate limit exceeded", http.StatusTooManyRequests)
		return
	}

	// 2. Admission. Fast path: a slot is free.
	select {
	case g.slots <- struct{}{}:
	default:
		// Slow path: join the line, unless it is full.
		if g.queued.Add(1) > int64(g.cfg.MaxQueue) {
			g.queued.Add(-1)
			g.metrics.queueFull.Add(1)
			w.Header().Set("Retry-After", "2")
			http.Error(w, "server busy, queue full", http.StatusServiceUnavailable)
			return
		}
		timer := time.NewTimer(g.cfg.QueueTimeout)
		select {
		case g.slots <- struct{}{}:
			g.queued.Add(-1)
			timer.Stop()
		case <-timer.C:
			g.queued.Add(-1)
			g.metrics.queueTimeout.Add(1)
			http.Error(w, "timed out waiting in queue", http.StatusServiceUnavailable)
			return
		case <-r.Context().Done():
			g.queued.Add(-1)
			timer.Stop()
			return // client gave up
		}
	}
	defer func() { <-g.slots }()
	g.metrics.queueWait.observe(time.Since(start))

	// 3. Forward (streams).
	g.next.ServeHTTP(w, r)
}

// clientKey: the API key if the caller sent one, else the IP.
func clientKey(r *http.Request) string {
	if k := r.Header.Get("X-API-Key"); k != "" {
		return "key:" + k
	}
	if a := r.Header.Get("Authorization"); strings.HasPrefix(a, "Bearer ") {
		return "key:" + strings.TrimPrefix(a, "Bearer ")
	}
	host, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		host = r.RemoteAddr
	}
	return "ip:" + host
}

func strconv1(d time.Duration) string {
	s := int(d.Seconds() + 0.999)
	if s < 1 {
		s = 1
	}
	return fmt.Sprint(s)
}
