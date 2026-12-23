"""Chunking and embeddings.

Embedding model: BAAI/bge-small-en-v1.5 (33M parameters, 384 numbers per text), run on the
CPU with ONNX Runtime via fastembed. The GPU is held by llm-server; this model is small
enough that CPU is fine (tens of chunks per second).
"""
import os
import re

from fastembed import TextEmbedding

MODEL = os.environ.get("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
# bge models were trained with this prefix on the *query* side only (not on documents).
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

_model = None


def model():
    global _model
    if _model is None:
        _model = TextEmbedding(MODEL, cache_dir=os.environ.get("FASTEMBED_CACHE", "/models"))
    return _model


def embed_docs(texts):
    return [e.tolist() for e in model().embed(texts, batch_size=32)]


def embed_query(text):
    return next(iter(model().embed([QUERY_PREFIX + text]))).tolist()


def chunk(text, max_words=200, overlap=40):
    """Split on paragraphs, then pack paragraphs into ~max_words chunks.

    Overlap: each chunk repeats the last `overlap` words of the previous one, so a fact
    that straddles a boundary is still whole in at least one chunk.
    """
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    words, chunks = [], []
    for p in paras:
        pw = p.split()
        if words and len(words) + len(pw) > max_words:
            chunks.append(" ".join(words))
            words = words[-overlap:]
        words.extend(pw)
        while len(words) > max_words:  # one very long paragraph
            chunks.append(" ".join(words[:max_words]))
            words = words[max_words - overlap:]
    if words:
        chunks.append(" ".join(words))
    return chunks
