package main

import (
	"fmt"
	"net/http"
	"sync"
	"sync/atomic"
	"time"
)

// Hand-written Prometheus text format, to stay dependency-free.
type metrics struct {
	g            *gateway
	requests     atomic.Int64
	rateLimited  atomic.Int64
	queueFull    atomic.Int64
	queueTimeout atomic.Int64
	queueWait    histogram
}

func (m *metrics) serve(w http.ResponseWriter, _ *http.Request) {
	w.Header().Set("Content-Type", "text/plain; version=0.0.4")
	fmt.Fprintf(w, "# HELP gateway_queue_depth Requests waiting for a model slot.\n# TYPE gateway_queue_depth gauge\ngateway_queue_depth %d\n", m.g.queued.Load())
	fmt.Fprintf(w, "# HELP gateway_inflight Requests currently at the model.\n# TYPE gateway_inflight gauge\ngateway_inflight %d\n", len(m.g.slots))
	fmt.Fprintf(w, "# TYPE gateway_requests_total counter\ngateway_requests_total %d\n", m.requests.Load())
	fmt.Fprintf(w, "# TYPE gateway_rejected_total counter\n")
	fmt.Fprintf(w, "gateway_rejected_total{reason=\"rate_limit\"} %d\n", m.rateLimited.Load())
	fmt.Fprintf(w, "gateway_rejected_total{reason=\"queue_full\"} %d\n", m.queueFull.Load())
	fmt.Fprintf(w, "gateway_rejected_total{reason=\"queue_timeout\"} %d\n", m.queueTimeout.Load())
	m.queueWait.write(w, "gateway_queue_wait_seconds")
}

var waitBuckets = []float64{0.01, 0.05, 0.1, 0.5, 1, 2, 5, 10, 30, 60}

type histogram struct {
	mu     sync.Mutex
	counts [11]int64 // len(waitBuckets)+1, last is +Inf
	sum    float64
	n      int64
}

func (h *histogram) observe(d time.Duration) {
	s := d.Seconds()
	h.mu.Lock()
	defer h.mu.Unlock()
	i := 0
	for i < len(waitBuckets) && s > waitBuckets[i] {
		i++
	}
	h.counts[i]++
	h.sum += s
	h.n++
}

func (h *histogram) write(w http.ResponseWriter, name string) {
	h.mu.Lock()
	defer h.mu.Unlock()
	fmt.Fprintf(w, "# TYPE %s histogram\n", name)
	var cum int64
	for i, le := range waitBuckets {
		cum += h.counts[i]
		fmt.Fprintf(w, "%s_bucket{le=\"%g\"} %d\n", name, le, cum)
	}
	cum += h.counts[len(waitBuckets)]
	fmt.Fprintf(w, "%s_bucket{le=\"+Inf\"} %d\n%s_sum %g\n%s_count %d\n", name, cum, name, h.sum, name, h.n)
}
