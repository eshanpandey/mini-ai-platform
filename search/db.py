"""Schema and the two single-signal searches (keyword, vector)."""
import os

import psycopg
from pgvector import Vector
from pgvector.psycopg import register_vector

DIM = 384  # bge-small-en-v1.5 output size

SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS chunks (
    id         bigserial PRIMARY KEY,
    doc_id     text NOT NULL,
    title      text NOT NULL,
    chunk_idx  int  NOT NULL,
    content    text NOT NULL,
    -- Keyword side: Postgres keeps a stemmed word list ("tsvector") in sync automatically.
    tsv        tsvector GENERATED ALWAYS AS (to_tsvector('english', title || ' ' || content)) STORED,
    -- Meaning side: the embedding.
    embedding  vector({DIM}) NOT NULL,
    model      text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (doc_id, chunk_idx)
);
CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (tsv);
-- HNSW: a graph index for approximate nearest-neighbour search. Fast, slightly inexact.
CREATE INDEX IF NOT EXISTS chunks_emb_idx ON chunks USING hnsw (embedding vector_cosine_ops);
"""


def connect():
    conn = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)
    return conn


def init(conn):
    conn.execute(SCHEMA)


def replace_doc(conn, doc_id, title, chunks, embeddings, model):
    """Re-ingesting a document replaces all its chunks in one transaction."""
    with conn.transaction():
        conn.execute("DELETE FROM chunks WHERE doc_id = %s", (doc_id,))
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO chunks (doc_id, title, chunk_idx, content, embedding, model) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                [(doc_id, title, i, c, Vector(e), model) for i, (c, e) in enumerate(zip(chunks, embeddings))],
            )


def keyword_search(conn, query, k):
    """Full-text search ranked by ts_rank_cd (cover density).

    Note: this is BM25-like, not BM25. Postgres ranks by term frequency and proximity but
    has no corpus-wide IDF. For true BM25 you'd use ParadeDB's pg_search or Elasticsearch.
    """
    rows = conn.execute(
        """
        SELECT id, doc_id, title, content, ts_rank_cd(tsv, q) AS score
        FROM chunks, websearch_to_tsquery('english', %s) q
        WHERE tsv @@ q
        ORDER BY score DESC
        LIMIT %s
        """,
        (query, k),
    ).fetchall()
    return [_row(r) for r in rows]


def vector_search(conn, query_embedding, k):
    """Nearest chunks by cosine distance (<=>). score = 1 - distance = cosine similarity."""
    rows = conn.execute(
        """
        SELECT id, doc_id, title, content, 1 - (embedding <=> %s) AS score
        FROM chunks
        ORDER BY embedding <=> %s
        LIMIT %s
        """,
        (Vector(query_embedding), Vector(query_embedding), k),
    ).fetchall()
    return [_row(r) for r in rows]


def _row(r):
    return {"id": r[0], "doc_id": r[1], "title": r[2], "content": r[3], "score": float(r[4])}
