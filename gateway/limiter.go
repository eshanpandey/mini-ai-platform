package main

import (
	"context"
	"sync"
	"time"
)

// Token bucket: each client has a bucket holding up to `burst` tokens, refilled at `rate`
// tokens per second. A request spends one token; an empty bucket means 429.
// Refill is computed lazily from elapsed time, so there is no ticker per client.
type bucket struct {
	tokens float64
	last   time.Time
}

type limiter struct {
	mu      sync.Mutex
	rate    float64
	burst   float64
	buckets map[string]*bucket
	now     func() time.Time // swappable in tests
}

func newLimiter(rate float64, burst int) *limiter {
	return &limiter{rate: rate, burst: float64(burst), buckets: map[string]*bucket{}, now: time.Now}
}

// allow spends a token if one is available. If not, it returns how long until one is.
func (l *limiter) allow(key string) (bool, time.Duration) {
	l.mu.Lock()
	defer l.mu.Unlock()
	now := l.now()
	b, ok := l.buckets[key]
	if !ok {
		b = &bucket{tokens: l.burst, last: now}
		l.buckets[key] = b
	}
	b.tokens = min(l.burst, b.tokens+now.Sub(b.last).Seconds()*l.rate)
	b.last = now
	if b.tokens >= 1 {
		b.tokens--
		return true, 0
	}
	return false, time.Duration((1 - b.tokens) / l.rate * float64(time.Second))
}

// cleanupLoop drops buckets idle long enough to be full again, so memory stays bounded.
func (l *limiter) cleanupLoop(ctx context.Context, every time.Duration) {
	t := time.NewTicker(every)
	defer t.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-t.C:
			l.mu.Lock()
			idle := time.Duration(l.burst / l.rate * float64(time.Second))
			for k, b := range l.buckets {
				if l.now().Sub(b.last) > idle {
					delete(l.buckets, k)
				}
			}
			l.mu.Unlock()
		}
	}
}
