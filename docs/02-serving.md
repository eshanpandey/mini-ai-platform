# Part 2: serving an LLM on the cluster

Server: llama.cpp server (`ghcr.io/ggml-org/llama.cpp:server-cuda`). Model: Qwen2.5-1.5B-Instruct, GGUF Q4_K_M.

## Concepts first
- **Prefill**: the model reads your whole prompt in one parallel pass. Compute-bound. It decides **time to first token (TTFT)**: longer prompt, longer TTFT.
- **Decode**: then it generates one token at a time, each step reading all the weights again. Memory-bandwidth-bound. It decides **tokens/sec**.
- **KV cache**: during decode the model reuses the keys and values of every earlier token instead of recomputing them. That cache lives in VRAM and grows with context length x parallel requests.
  - Per token = 2 (K and V) x layers x KV heads x head dim x 2 bytes (fp16).
  - Qwen2.5-1.5B: 2 x 28 x 2 x 128 x 2 = ~28 KB per token. A 4096-token context is ~115 MB.
  - Weights at Q4_K_M are ~1.1 GB. Your 4 GB card minus ~0.5 GB Windows use leaves room for KV cache.
- **Parallel slots** (`--parallel N`): llama.cpp splits the context (`-c`) across N slots and batches their decode steps together (continuous batching). More slots means more throughput, but each request gets `c / N` context.

Exercise: how much KV cache would a 32k context take with `--parallel 4`? Would it fit?

## Your steps
1. Open `infra/k8s/llm-server.yaml` and fill the 4 TODOs.
2. Apply it: `kubectl --context k3d-ai apply -f infra/k8s/llm-server.yaml`
3. Watch the model download and load: `kubectl --context k3d-ai logs -f deploy/llm-server`
4. Test it: `kubectl --context k3d-ai port-forward svc/llm-server 8080:8080`, then open http://localhost:8080 (llama.cpp has a built-in chat UI).

## Status 2026-12-23: working on the GPU
- Cause of `failed to initialize CUDA: named symbol not found`: this Docker Desktop version (engine 25.0.3, older than 4.31.1) mounts only part of the NVIDIA driver folder into containers. Newer drivers (555+) also need `libnvdxgdmal.so.1`, so CUDA fails. Same error under plain `docker run --gpus all`, so it was never our CDI setup.
- Fix: Terraform mounts the whole driver folder (`C:\Windows\System32\DriverStore\FileRepository\nvami.inf_amd64_*`) into the k3d node (`var.nvidia_driver_dir`). After a driver update, set that variable to the new folder name. Upgrading Docker Desktop would also fix it.
- Docker's data disk moved to `D:\Docker\wsl\data` (`wsl --manage docker-desktop-data --move`), so pulls no longer fill C:.
- Result: model on the GPU (VRAM 0.9 to 2.0 GB). Warm request: time to first token ~0.3 s, ~99 tokens/sec. The very first request took ~70 s: CUDA compiling GPU code for the 1650 Ti on first use; `CUDA_CACHE_PATH` on the volume now keeps it.

## Gateway (gateway/, infra/k8s/gateway.yaml)
- Per-client token bucket (key = `X-API-Key`, bearer token, else IP): 2 req/s, burst 5. Over it -> 429 with Retry-After.
- At most 2 requests at the model (= `--parallel 2`), up to 16 waiting. Line full -> 503 at once (backpressure). Waited 60 s -> 503.
- Streams: `FlushInterval = -1` pushes every SSE chunk straight through.
- `/metrics`: `gateway_queue_depth` (KEDA will scale on this in Part 6), inflight, rejections by reason, queue-wait histogram.
- Tested 2026-12-23: 12 requests from one client -> 5 x 200, 7 x 429. 24 clients at once -> 18 x 200 (2 running + 16 queued), 6 x 503.
- Deploy: `docker build -t gateway:dev gateway`, `k3d image import gateway:dev -c ai`, `kubectl apply -f infra/k8s/gateway.yaml`.

## Benchmark (bench/bench.py, results in bench/results.csv), 2026-12-23
Straight at llm-server, `-c 4096 --parallel 2`, 128 max output tokens. Prompt sizes are approximate.

| prompt | conc | TTFT p50 | TTFT p95 | decode tok/s per request |
|---|---|---|---|---|
| 128 | 1 | 0.43 s | 0.43 s | 94 |
| 128 | 8 | 2.1 s | 3.9 s | 54 |
| 512 | 1 | 1.2 s | 1.2 s | 92 |
| 512 | 8 | 5.5 s | 9.9 s | 57 |
| 1500 | 1 | 3.2 s | 3.2 s | 87 |
| 1500 | 8 | 15.2 s | 27.4 s | 31 |

What it shows:
- TTFT grows with prompt length (prefill is compute-bound) and with concurrency (requests 3-8 wait for one of the 2 slots).
- Per-request decode speed drops as slots share the GPU, but the 2 slots together beat 1 (continuous batching).
- Above concurrency 2, extra requests only add queueing: that's why the gateway caps inflight at 2 and pushes back with 503.

## Status 2026-12-22 (superseded)
- Pod runs and serves on 8080, but `ggml_cuda_init: failed to initialize CUDA: named symbol not found`, so it runs on the CPU.
- Found: the CDI spec maps libcuda.so.1 straight to the driver store copy. Real WSL uses a small shim at /usr/lib/wsl/lib/libcuda.so.1 (in the node: /usr/lib/x86_64-linux-gnu/libcuda.so.1, 188 KB). I hand-patched the node spec to mount the shim and put /usr/lib/wsl/lib first in update-ldcache. The shim is now picked, but CUDA still fails. Next: test the llama.cpp image directly with `docker run --gpus all` to split "image vs our CDI setup"; check the CUDA compat lib in /usr/local/cuda-12.8/compat.
- The hand patch is drift and is not in the hook yet.
- Blocked 2026-12-22: C: drive full (Docker images on C:).
