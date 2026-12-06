"""Recall@5 for vector-only, keyword-only and hybrid retrieval."""
import json
import os
import sys
from pathlib import Path

import httpx

KB = os.environ.get("KB_URL", "http://localhost:8002")
QUERIES = json.loads((Path(__file__).parent / "queries.json").read_text())
K = 5


def hits(query: str, mode: str) -> list[str]:
    r = httpx.post(f"{KB}/search", json={"query": query, "k": K, "mode": mode}, timeout=60)
    r.raise_for_status()
    return [x["card_id"] for x in r.json()["results"]]


def recall(mode: str) -> float:
    found = 0
    for q in QUERIES:
        got = set(hits(q["query"], mode))
        found += 1 if got & set(q["expected"]) else 0
    return found / len(QUERIES)


if __name__ == "__main__":
    results = {m: round(recall(m), 3) for m in ("vector", "keyword", "hybrid")}
    print(json.dumps(results))
    Path(__file__).parent.joinpath("results.json").write_text(json.dumps(results, indent=2))
    baseline_file = Path(__file__).parent / "baseline.json"
    if "--gate" in sys.argv and baseline_file.exists():
        base = json.loads(baseline_file.read_text())["hybrid"]
        if results["hybrid"] < base - 0.02:
            print(f"FAIL: hybrid recall {results['hybrid']} below baseline {base}")
            sys.exit(1)
