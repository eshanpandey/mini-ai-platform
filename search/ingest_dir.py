"""Send every .md / .txt file under a folder to the search service.

  kubectl --context k3d-ai port-forward svc/search 8001:8001
  python search/ingest_dir.py docs --url http://localhost:8001

Part 4 replaces this with a scheduled, retrying Kubernetes job.
"""
import argparse
import json
import pathlib
import urllib.request


def post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--url", default="http://localhost:8001")
    a = ap.parse_args()
    root = pathlib.Path(a.folder)
    for p in sorted(root.rglob("*")):
        if p.suffix.lower() not in {".md", ".txt"} or not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        first = next((ln for ln in text.splitlines() if ln.strip()), p.stem)
        title = first.lstrip("# ").strip() or p.stem
        res = post(a.url + "/ingest", {"doc_id": p.relative_to(root).as_posix(), "title": title, "text": text})
        print(f"{res['doc_id']}: {res['chunks']} chunks in {res['ms']} ms")


if __name__ == "__main__":
    main()
