"""Reciprocal Rank Fusion (RRF): merge several ranked lists into one.

Why: keyword search and vector search give scores on different scales (ts_rank ~0.1,
cosine ~0.8), so you can't just add them. RRF ignores the scores and uses only each
result's *position* in each list:

    rrf_score(doc) = sum over lists that contain doc of  1 / (k + rank)

rank starts at 1 for the top result. k (usually 60) damps the top spots so one list
can't dominate. A doc found by both searches gets two terms, so it rises.

Example, k = 60:
    keyword: [A, B]      vector: [B, C]
    A = 1/61             = 0.01639
    B = 1/62 + 1/61      = 0.03252   <- in both lists, so it wins
    C = 1/62             = 0.01613
    result: [B, A, C]
"""


def rrf(result_lists, k=60, limit=10):
    """Merge ranked lists of results.

    result_lists: list of lists. Each inner list is ordered best first, and each item is a
        dict with at least an "id" key (the chunk id). The same id can appear in several lists.
    k: the damping constant above.
    limit: how many merged results to return.

    Returns: a list of at most `limit` dicts, best first. Each is the item's dict (take it
        from the first list it appeared in) plus "rrf_score": float. Break ties by id
        (smaller first) so the order is deterministic.
    """
    # TODO (Eshan): implement. About 10 lines. Check with:  python -m pytest search -q
    raise NotImplementedError("rrf() is your TODO, see search/rrf.py")
