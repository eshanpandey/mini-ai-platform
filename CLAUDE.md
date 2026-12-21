# Mini AI Platform

Learning project: Eshan builds a self-hosted RAG + LLM serving stack on a local k3d cluster to learn AI infra engineering. Plan: docs/learning-plan.md.

## How Claude works here
- Teach first. Explain the concept in a few lines, then let Eshan type the key commands and write the key code. Claude reviews, unblocks, and writes only glue or boilerplate unless asked.
- Token-frugal: short replies, no file dumps, read files with offsets or grep, never paste large logs; summarize them.
- Hardware: GTX 1650 Ti, 4 GB VRAM, Windows 11 + Docker Desktop (WSL2). Models must be Q4 GGUF, 1-3B.
- Eshan already knows Go, Kubernetes (GKE), Docker, GCP, Postgres, Redis, some Terraform, RAG retrieval (AlloyDB + embeddings). Skip basics of those.
