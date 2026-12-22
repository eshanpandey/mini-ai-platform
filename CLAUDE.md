# Mini AI Platform

Learning project: Eshan builds a self-hosted RAG + LLM serving stack on a local k3d cluster to learn AI infra engineering. Plan: docs/learning-plan.md.

## How Claude works here
- Opus is the orchestrator and reviewer. Delegate work (Eshan's rule, 2026-12-17):
  - Reading docs, web pages, logs or code: the `reader` subagent (Haiku).
  - Writing code, manifests, Terraform: the `coder` subagent (Sonnet), one scoped task each, naming files and a done condition.
  - Opus reviews every coder diff (correctness, bounds, secrets, 4 GB VRAM fit) before it is accepted, and sends fixes back to `coder` rather than rewriting.
  - Opus does not read large files or write large code itself.
- Teach as you review: tell Eshan what was built, the concept behind it, and what to check. Eshan runs cluster-changing commands (apply, install, docker) himself.
- Token-frugal: short replies, no file dumps, read files with offsets or grep, never paste large logs; summarize them.
- Hardware: GTX 1650 Ti, 4 GB VRAM, Windows 11 + Docker Desktop (WSL2). Models must be Q4 GGUF, 1-3B.
- Eshan already knows Go, Kubernetes (GKE), Docker, GCP, Postgres, Redis, some Terraform, RAG retrieval (AlloyDB + embeddings). Skip basics of those.
- Push every commit to GitHub (`origin main`) as you go (Eshan, 2026-12-21).
- Define every new term in plain words the first time it appears, in messages and TODO hints. Eshan is not yet fluent in ML jargon (Eshan, 2026-12-22).
