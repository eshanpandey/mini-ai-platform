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
