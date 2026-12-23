"""Benchmark the model server: time to first token (TTFT) and decode speed.

For each (concurrency, prompt length) it fires `concurrency` streaming requests at once,
several rounds, and reports:
  - TTFT p50/p95: from sending the request to the first generated token (queue + prefill).
  - decode tok/s per request: tokens after the first / time after the first.
  - total tok/s: all tokens generated / wall time (the GPU's throughput).

Stdlib only. Point it straight at llm-server (port-forward 8080) to measure the model, or at
the gateway to see queueing. Each request uses its own X-API-Key so the rate limiter
doesn't interfere.

  kubectl --context k3d-ai port-forward svc/llm-server 8080:8080
  python bench/bench.py --url http://localhost:8080 --out bench/results.csv
"""
import argparse
import csv
import json
import statistics
import threading
import time
import urllib.request

FILLER = "The quick brown fox jumps over the lazy dog. "  # ~10 tokens


def one_request(url, prompt_tokens, max_tokens, key):
    body = json.dumps({
        "messages": [{"role": "user", "content": FILLER * (prompt_tokens // 10) + "\nSummarize the text above."}],
        "max_tokens": max_tokens,
        "stream": True,
        "temperature": 0,
        "cache_prompt": False,  # measure real prefill, not llama.cpp's prompt cache
    }).encode()
    req = urllib.request.Request(url + "/v1/chat/completions", data=body, headers={
        "Content-Type": "application/json", "X-API-Key": key})
    t0 = time.perf_counter()
    first = None
    n = 0
    with urllib.request.urlopen(req, timeout=300) as resp:
        for raw in resp:
            line = raw.decode().strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            chunk = json.loads(line[5:])
            if not chunk.get("choices"):
                continue
            if chunk["choices"][0].get("delta", {}).get("content"):
                n += 1
                if first is None:
                    first = time.perf_counter()
    end = time.perf_counter()
    if first is None:
        return None
    decode = (n - 1) / (end - first) if n > 1 and end > first else 0.0
    return {"ttft": first - t0, "decode_tps": decode, "tokens": n}


def run_case(url, conc, prompt_tokens, max_tokens, rounds):
    results, lock = [], threading.Lock()
    wall = 0.0
    for r in range(rounds):
        def worker(i):
            try:
                res = one_request(url, prompt_tokens, max_tokens, f"bench-{r}-{i}")
            except Exception as e:  # noqa: BLE001 - report and keep going
                print(f"  request failed: {e}")
                res = None
            if res:
                with lock:
                    results.append(res)
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(conc)]
        t0 = time.perf_counter()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        wall += time.perf_counter() - t0
    if not results:
        return None
    ttfts = sorted(x["ttft"] for x in results)
    p95 = ttfts[min(len(ttfts) - 1, int(0.95 * len(ttfts)))]
    return {
        "concurrency": conc, "prompt_tokens": prompt_tokens, "requests": len(results),
        "ttft_p50_ms": round(statistics.median(ttfts) * 1000),
        "ttft_p95_ms": round(p95 * 1000),
        "decode_tps_per_req": round(statistics.mean(x["decode_tps"] for x in results), 1),
        "total_tps": round(sum(x["tokens"] for x in results) / wall, 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8080")
    ap.add_argument("--concurrency", default="1,2,4,8")
    # Each llama.cpp slot gets c / parallel = 4096 / 2 = 2048 tokens, so stay under that.
    ap.add_argument("--prompts", default="128,512,1500")
    ap.add_argument("--max-tokens", type=int, default=128)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    one_request(a.url, 64, 8, "warmup")  # first call can include one-time GPU code compilation
    rows = []
    for p in map(int, a.prompts.split(",")):
        for c in map(int, a.concurrency.split(",")):
            row = run_case(a.url, c, p, a.max_tokens, a.rounds)
            if row:
                rows.append(row)
                print(row, flush=True)
    if a.out and rows:
        with open(a.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
