"""GitHub scout: recently created, popular repos via the Search API, fetched through M5.
M5 adds the token, so this file holds no secrets."""
import argparse
import json
import os
from datetime import date, timedelta
from pathlib import Path

import httpx

TOOLS_URL = os.environ.get("TOOLS_URL", "http://localhost:8001")
RAW_DIR = Path(os.environ.get("RAW_DIR", "data/raw"))
SEARCH = "https://api.github.com/search/repositories"
TOPICS = ["saas", "productivity", "education", "developer-tools", "health", "automation"]


def fetch(url: str) -> dict:
    r = httpx.post(f"{TOOLS_URL}/fetch", json={"url": url}, timeout=30)
    r.raise_for_status()
    return r.json()


def to_record(repo: dict, blocked: int) -> dict:
    return {
        "source": "github",
        "source_id": str(repo["id"]),
        "title": repo.get("name") or "",
        "url": repo.get("html_url"),
        "text": repo.get("description") or "",
        "topics": repo.get("topics") or [],
        "points": repo.get("stargazers_count") or 0,
        "num_comments": repo.get("open_issues_count") or 0,
        "published_at": (repo.get("created_at") or "")[:10] or None,
        "fetched_at": date.today().isoformat(),
        "blocked_spans": blocked,
    }


def scout(topics=TOPICS, per_page: int = 50, days: int = 365) -> list[dict]:
    since = (date.today() - timedelta(days=days)).isoformat()
    records: dict[str, dict] = {}
    for topic in topics:
        url = (f"{SEARCH}?q=topic:{topic}+created:>{since}+stars:>5"
               f"&sort=stars&order=desc&per_page={per_page}")
        try:
            data = fetch(url)
        except httpx.HTTPError as e:
            print(f"topic {topic} failed: {e}")
            continue  # one bad topic should not stop the others
        items = json.loads(data["body"]).get("items", [])
        for repo in items:
            records[str(repo["id"])] = to_record(repo, data.get("blocked_spans", 0))
    return list(records.values())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-page", type=int, default=50)
    args = ap.parse_args()
    records = scout(per_page=args.per_page)
    out = RAW_DIR / "github"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{date.today().isoformat()}.jsonl"
    with path.open("w") as f:
        for rec in records:
            f.write(json.dumps(rec) + "\n")
    print(f"wrote {len(records)} records to {path}")


if __name__ == "__main__":
    main()
