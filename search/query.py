"""Try a search from the command line.

  python search/query.py "how does the gateway push back" --mode hybrid
"""
import argparse
import json
import urllib.error
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("query")
ap.add_argument("--mode", default="hybrid", choices=["keyword", "vector", "hybrid"])
ap.add_argument("--k", type=int, default=3)
ap.add_argument("--url", default="http://localhost:8001")
a = ap.parse_args()

req = urllib.request.Request(a.url + "/search", headers={"Content-Type": "application/json"},
                             data=json.dumps({"query": a.query, "k": a.k, "mode": a.mode}).encode())
try:
    d = json.load(urllib.request.urlopen(req, timeout=60))
except urllib.error.HTTPError as e:
    raise SystemExit(f"{a.mode}: HTTP {e.code} {e.read().decode()[:200]}")
print(f"{a.mode} ({d['ms']} ms)")
for r in d["results"]:
    score = r.get("rrf_score", r["score"])
    print(f"  {score:.3f}  {r['doc_id']:<20} {r['content'][:70]!r}")
