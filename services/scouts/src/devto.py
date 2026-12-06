"""dev.to scout: recent articles by tag via the public API, fetched through M5."""
import argparse
import json
import os
from datetime import date
from pathlib import Path

import httpx

TOOLS_URL = os.environ.get("TOOLS_URL", "http://localhost:8001")
RAW_DIR = Path(os.environ.get("RAW_DIR", "data/raw"))
API = "https://dev.to/api/articles"
TAGS = ["showdev", "startup", "saas", "productivity", "webdev", "ai", "opensource", "learning"]


def fetch(url: str) -> dict:
    r = httpx.post(f"{TOOLS_URL}/fetch", json={"url": url}, timeout=30)
    r.raise_for_status()
    return r.json()


def to_record(a: dict, blocked: int) -> dict:
    return {
        "source": "devto",
        "source_id": str(a["id"]),
        "title": a.get("title") or "",
        "url": a.get("url"),
        "text": a.get("description") or "",
        "topics": a.get("tag_list") or [],
        "points": a.get("public_reactions_count") or 0,
        "num_comments": a.get("comments_count") or 0,
        "published_at": (a.get("published_at") or "")[:10] or None,
        "fetched_at": date.today().isoformat(),
        "blocked_spans": blocked,
    }


def scout(tags=TAGS, pages: int = 3, per_page: int = 100) -> list[dict]:
    records: dict[str, dict] = {}
    for tag in tags:
        for page in range(1, pages + 1):
            url = f"{API}?tag={tag}&per_page={per_page}&page={page}"
            try:
                data = fetch(url)
            except httpx.HTTPError as e:
                print(f"tag {tag} page {page} failed: {e}")
                break  # move on to the next tag
            items = json.loads(data["body"])
            if not items:
                break  # empty source
            for a in items:
                records[str(a["id"])] = to_record(a, data.get("blocked_spans", 0))
    return list(records.values())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=3)
    args = ap.parse_args()
    records = scout(pages=args.pages)
    out = RAW_DIR / "devto"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{date.today().isoformat()}.jsonl"
    with path.open("w") as f:
        for rec in records:
            f.write(json.dumps(rec) + "\n")
    print(f"wrote {len(records)} records to {path}")


if __name__ == "__main__":
    main()
