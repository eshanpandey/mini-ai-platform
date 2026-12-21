# Learning plan: AI infra engineer

You already have: Go, Kubernetes on GKE, Docker, Postgres/Redis, some Terraform, embeddings + retrieval (Learnyst AI search, recall 14.5% to 90%).
Gaps this project closes: GPUs in containers and Kubernetes, LLM inference internals, vector search internals, Prometheus/Grafana, Helm, KEDA, Argo, evals, fine-tuning, Bash/Linux.

Each part: concepts to learn, what you build, and a checkpoint you should be able to explain in an interview.

## Part 1. Cluster with GPUs (week 1)
- Concepts: NVIDIA driver vs CUDA runtime vs container toolkit; how WSL2 exposes the GPU (`/dev/dxg`); container runtimes (containerd, runc, the nvidia runtime hook); Kubernetes device plugins and extended resources (`nvidia.com/gpu`); RuntimeClass; why GPUs can't be fractionally requested by default (time-slicing, MIG, MPS); Terraform state, providers, `local-exec`.
- Build: k3d cluster on a k3s image with the NVIDIA toolkit, device plugin, a CUDA test pod, all provisioned by Terraform. Helm for the device plugin.
- Checkpoint: explain every hop from `nvidia.com/gpu: 1` in a pod spec down to the driver.

## Part 2. LLM serving + Go gateway (weeks 2-3)
- Concepts: prefill vs decode, KV cache and why it eats VRAM, TTFT vs tokens/sec vs throughput, continuous batching, PagedAttention (vLLM), quantization (GGUF Q4_K_M, what bits/weight buys), context length cost, SSE streaming.
- Build: llama.cpp server Deployment requesting one GPU; Go gateway with token-bucket rate limiting, bounded queue, backpressure (429/503), SSE passthrough. Benchmark across concurrency (1/2/4/8) and context (512/2k/4k).
- Checkpoint: explain why vLLM won't fit in 4 GB, and where your throughput curve flattens and why.

## Part 3. Embeddings + hybrid retrieval (week 4)
- Concepts: bi-encoders, normalization and cosine, HNSW vs IVF, BM25, Reciprocal Rank Fusion, chunking strategies, batching on a small GPU.
- Build: Python bge-small worker, pgvector (you know Postgres) with tsvector BM25-style + vector, RRF in SQL or Go.
- Checkpoint: when hybrid beats pure vector, with your own numbers.

## Part 4. Batch jobs (week 5)
- Concepts: idempotency, at-least-once delivery, exponential backoff with jitter, dead-letter queues, CronJobs vs a queue.
- Build: nightly re-embed + ingestion with jobqueue-go (Go, your strength) as a k8s CronJob plus worker Deployment.

## Part 5. Observability + evals (week 6)
- Concepts: Prometheus pull model, exporters, PromQL rate/histogram_quantile, RED/USE metrics, DCGM metrics on consumer GPUs (limited, so nvidia-smi exporter), tracing LLM calls, recall@k, MRR, golden sets.
- Build: kube-prometheus-stack via Helm, GPU exporter, Grafana dashboard (GPU util, VRAM, TTFT p95, queue depth), Langfuse, 30-50 question eval set.

## Part 6. Scale to zero (week 7)
- Concepts: HPA vs KEDA, scalers, cold start budget (image pull, model load into VRAM), why one GPU makes scale-to-zero the only real autoscaling.
- Build: KEDA ScaledObject on gateway queue depth; measure cold start.

## Stretch (week 8+)
QLoRA on Qwen2.5-0.5B (LoRA rank, 4-bit NF4, gradient checkpointing), Argo Workflows pipeline, CI running the eval set and failing on recall regression.

## Write-up
vLLM vs llama.cpp vs Ollama: architecture, memory model, batching, when each fits.
