# Part 3: document search (embeddings + hybrid retrieval)

Goal: given a question, find the passages ("chunks") of your documents most likely to hold the answer, so the model can answer from them. That's the R in RAG (retrieval-augmented generation).

## What's running
- `postgres` (StatefulSet, `pgvector/pgvector:pg17`): one table `chunks` holds each chunk's text, a keyword index, and its embedding. Password in Secret `pg-auth` (created by hand, not in git).
- `search` (Deployment, `search/`): FastAPI app. `/ingest` chunks a document, embeds it, stores it. `/search` searches by `keyword`, `vector`, or `hybrid`.
- Embeddings run on the **CPU** (ONNX Runtime via fastembed), because llm-server holds the only GPU. bge-small is 33M parameters, so CPU is fine: ~15 ms per query, ~1 s per document.

## Concepts
- **Chunking**: documents are split into ~200-word pieces with a 40-word overlap. Smaller chunks give precise matches but lose context; the overlap keeps facts that straddle a boundary whole. Each chunk is embedded as `title: chunk`, so it remembers which document it came from.
- **Embedding**: a model turns text into a list of numbers (here 384) so that texts with similar *meaning* get nearby lists. bge-small-en-v1.5 wants a fixed instruction prefix on the *query* only (see `embed.py`).
- **Vector search**: find the chunks whose embedding is closest to the query's, by cosine similarity. pgvector's **HNSW** index is a graph that finds near neighbours fast without comparing against every row (approximate: may rarely miss one).
- **Keyword search**: Postgres full-text search. `tsvector` stores the stemmed words of each chunk ("running" -> "run"), and `ts_rank_cd` ranks matches. This is BM25-like, not exact BM25 (no corpus-wide word rarity). For true BM25: ParadeDB `pg_search`, or Elasticsearch/OpenSearch.
- **Why hybrid**: each side fails differently. Keyword search nails exact terms (error messages, IDs, names like `libnvdxgdmal`) but misses paraphrases. Vector search gets paraphrases but can blur exact terms. Try it:
  - `"what happens when too many people send requests at once"`: keyword finds **nothing** (every word must match), vector finds the gateway section.
- **RRF (reciprocal rank fusion)**: merges the two ranked lists using only positions, because their scores aren't comparable. Details in `search/rrf.py`.

## Your step: write `rrf()`
1. Open `search/rrf.py`, read the docstring, implement `rrf()` (about 10 lines).
2. Test: `python -m pytest search -q` (5 tests; they all fail until you're done).
3. Ship it: `docker build -t search:dev search`, `k3d image import search:dev -c ai`, `kubectl --context k3d-ai rollout restart deploy/search`.
4. Try: `kubectl --context k3d-ai port-forward svc/search 8001:8001`, then `python search/query.py "what happens when too many people send requests at once" --mode hybrid`. Until step 3, hybrid answers HTTP 501.

Interview angle: be ready to say why you don't just add the scores (different scales and distributions), what k = 60 does (flattens the top ranks so one list can't dominate), and when a learned reranker (a cross-encoder) beats RRF.

## Commands
- Ingest a folder: `python search/ingest_dir.py docs`
- Query: `python search/query.py "<question>" --mode keyword|vector|hybrid`

## Status 2026-12-24
- Postgres + search deployed; `docs/` ingested (14 chunks). Keyword and vector work; hybrid waits on your `rrf()`.
- The corpus is tiny. Part 4 (batch ingestion) brings a larger set, and Part 5 measures recall@k on an eval set.
