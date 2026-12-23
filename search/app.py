"""Search service: ingest documents, search them by keyword, meaning, or both (hybrid).

  POST /ingest  {"doc_id", "title", "text"}         -> chunks, embeds, stores
  POST /search  {"query", "k": 5, "mode": "hybrid"}  mode = keyword | vector | hybrid
"""
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import db
import embed
from rrf import rrf

state = {}


@asynccontextmanager
async def lifespan(_):
    state["conn"] = db.connect()
    db.init(state["conn"])
    embed.model()  # load at startup, not on the first request
    yield
    state["conn"].close()


app = FastAPI(lifespan=lifespan)


class Doc(BaseModel):
    doc_id: str
    title: str
    text: str


class Query(BaseModel):
    query: str
    k: int = Field(5, ge=1, le=50)
    mode: str = Field("hybrid", pattern="^(keyword|vector|hybrid)$")


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.post("/ingest")
def ingest(doc: Doc):
    t0 = time.perf_counter()
    chunks = embed.chunk(doc.text)
    if not chunks:
        raise HTTPException(400, "empty document")
    # Embed "title: chunk" so a chunk keeps the context of the document it came from.
    vectors = embed.embed_docs([f"{doc.title}: {c}" for c in chunks])
    db.replace_doc(state["conn"], doc.doc_id, doc.title, chunks, vectors, embed.MODEL)
    return {"doc_id": doc.doc_id, "chunks": len(chunks), "ms": round((time.perf_counter() - t0) * 1000)}


@app.post("/search")
def search(q: Query):
    t0 = time.perf_counter()
    conn = state["conn"]
    # Each side fetches more than k, so fusion has candidates to work with.
    depth = max(q.k * 4, 20)
    if q.mode == "keyword":
        results = db.keyword_search(conn, q.query, q.k)
    elif q.mode == "vector":
        results = db.vector_search(conn, embed.embed_query(q.query), q.k)
    else:
        kw = db.keyword_search(conn, q.query, depth)
        vec = db.vector_search(conn, embed.embed_query(q.query), depth)
        try:
            results = rrf([kw, vec], limit=q.k)
        except NotImplementedError as e:
            raise HTTPException(501, str(e)) from e
    return {"mode": q.mode, "ms": round((time.perf_counter() - t0) * 1000), "results": results}
