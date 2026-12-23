// Gateway in front of the llama.cpp server.
//
// What it does, in request order:
//  1. Rate limit: a token bucket per client (API key header, else IP). Over the limit -> 429.
//  2. Admission: at most MaxInflight requests go to the model at once (= llama.cpp slots).
//     Up to MaxQueue more wait in line. Line full -> 503 right away (backpressure:
//     tell the client to back off instead of piling up work the GPU can't finish).
//     Waited longer than QueueTimeout -> 503.
//  3. Proxy: forwards to the model and flushes every chunk immediately, so streamed
//     answers (SSE, "stream": true) reach the client token by token.
//
// /metrics exposes queue depth and counters in Prometheus text format (Part 5 scrapes it,
// Part 6's KEDA scales on queue depth).
package main

import (
	"context"
	"errors"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"
)

func main() {
	cfg := loadConfig()
	upstream, err := url.Parse(cfg.Upstream)
	if err != nil {
		log.Fatalf("bad UPSTREAM_URL: %v", err)
	}

	proxy := httputil.NewSingleHostReverseProxy(upstream)
	proxy.FlushInterval = -1 // flush after every write: needed for token streaming
	proxy.ErrorHandler = func(w http.ResponseWriter, r *http.Request, err error) {
		if errors.Is(err, context.Canceled) {
			return // client went away
		}
		log.Printf("upstream error: %v", err)
		http.Error(w, "model server unavailable", http.StatusBadGateway)
	}

	gw := newGateway(cfg, proxy)
	mux := http.NewServeMux()
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, _ *http.Request) { w.Write([]byte("ok")) })
	mux.HandleFunc("/metrics", gw.metrics.serve)
	mux.Handle("/", gw)

	srv := &http.Server{Addr: cfg.Addr, Handler: mux, ReadHeaderTimeout: 10 * time.Second}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	go gw.limiter.cleanupLoop(ctx, 5*time.Minute)

	go func() {
		log.Printf("gateway on %s -> %s (inflight %d, queue %d, %.1f req/s burst %d per client)",
			cfg.Addr, cfg.Upstream, cfg.MaxInflight, cfg.MaxQueue, cfg.Rate, cfg.Burst)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Fatal(err)
		}
	}()
	<-ctx.Done()
	shutdown, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	_ = srv.Shutdown(shutdown) // lets in-flight generations finish
}

type config struct {
	Addr         string
	Upstream     string
	Rate         float64 // tokens (requests) added per second, per client
	Burst        int     // bucket size
	MaxInflight  int
	MaxQueue     int
	QueueTimeout time.Duration
}

func loadConfig() config {
	return config{
		Addr:         env("ADDR", ":8000"),
		Upstream:     env("UPSTREAM_URL", "http://llm-server:8080"),
		Rate:         envFloat("RATE_PER_SEC", 2),
		Burst:        envInt("BURST", 5),
		MaxInflight:  envInt("MAX_INFLIGHT", 2),
		MaxQueue:     envInt("MAX_QUEUE", 16),
		QueueTimeout: time.Duration(envInt("QUEUE_TIMEOUT_SEC", 60)) * time.Second,
	}
}

func env(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

func envInt(k string, def int) int {
	if n, err := strconv.Atoi(os.Getenv(k)); err == nil && n > 0 {
		return n
	}
	return def
}

func envFloat(k string, def float64) float64 {
	if f, err := strconv.ParseFloat(os.Getenv(k), 64); err == nil && f > 0 {
		return f
	}
	return def
}
