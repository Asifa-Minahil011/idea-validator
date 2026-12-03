"""Hacker News scout: Show HN posts via the Algolia API, fetched through M5."""
import argparse
import json
import os
from datetime import date
from pathlib import Path

import httpx

TOOLS_URL = os.environ.get("TOOLS_URL", "http://localhost:8001")
RAW_DIR = Path(os.environ.get("RAW_DIR", "data/raw"))
ALGOLIA = "https://hn.algolia.com/api/v1/search_by_date"


def fetch(url: str) -> dict:
    r = httpx.post(f"{TOOLS_URL}/fetch", json={"url": url}, timeout=30)
    r.raise_for_status()
    return r.json()


def to_record(hit: dict, blocked: int) -> dict:
    oid = hit["objectID"]
    return {
        "source": "hackernews",
        "source_id": oid,
        "title": hit.get("title") or "",
        "url": hit.get("url") or f"https://news.ycombinator.com/item?id={oid}",
        "text": hit.get("story_text") or "",
        "points": hit.get("points") or 0,
        "num_comments": hit.get("num_comments") or 0,
        "published_at": (hit.get("created_at") or "")[:10] or None,
        "fetched_at": date.today().isoformat(),
        "blocked_spans": blocked,
    }


def scout(pages: int = 5, per_page: int = 100) -> list[dict]:
    records = []
    for page in range(pages):
        url = f"{ALGOLIA}?tags=show_hn&hitsPerPage={per_page}&page={page}"
        try:
            data = fetch(url)
        except httpx.HTTPError as e:
            print(f"page {page} failed: {e}")  # failure handling: stop, keep what we have
            break
        hits = json.loads(data["body"]).get("hits", [])
        if not hits:
            break  # empty source
        records += [to_record(h, data.get("blocked_spans", 0)) for h in hits]
    return records


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=5)
    args = ap.parse_args()
    records = scout(pages=args.pages)
    out = RAW_DIR / "hackernews"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{date.today().isoformat()}.jsonl"
    with path.open("w") as f:
        for rec in records:
            f.write(json.dumps(rec) + "\n")
    print(f"wrote {len(records)} records to {path}")


if __name__ == "__main__":
    main()
