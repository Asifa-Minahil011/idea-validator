"""Turn raw scout records into idea cards: clean, dedupe by URL, insert.
Idempotent: running it twice adds no duplicates."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg

DSN = os.environ["DATABASE_URL"]
MIN_TEXT = 30
TAG_RX = re.compile(r"<[^>]+>")


def norm_url(u: str) -> str:
    p = urlparse(u.strip())
    q = [(k, v) for k, v in parse_qsl(p.query) if not k.startswith("utm_")]
    return urlunparse((p.scheme.lower() or "https", p.netloc.lower(),
                       p.path.rstrip("/"), "", urlencode(q), ""))


def card_id(url: str) -> str:
    return "card_" + hashlib.sha1(url.encode()).hexdigest()[:10]


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", TAG_RX.sub(" ", text or "")).strip()


def to_card(rec: dict) -> dict | None:
    if not rec.get("url"):
        return None
    url = norm_url(rec["url"])
    name = re.sub(r"^(Show HN|Launch HN):\s*", "", (rec.get("title") or "").strip())
    body = clean(rec.get("text", ""))
    text = f"{name}. {body}".strip()
    if not name or len(text) < MIN_TEXT:
        return None
    return {
        "id": card_id(url), "name": name[:200], "summary": (body or name)[:300],
        "niche_tags": rec.get("topics") or [], "source": rec["source"],
        "url": url, "published_at": rec.get("published_at"),
        "fetched_at": rec["fetched_at"], "text": text,
    }


def ingest(raw_dir: Path) -> None:
    schema = (Path(__file__).parent / "schema.sql").read_text()
    with psycopg.connect(DSN) as conn:
        conn.execute(schema)
        for src_dir in sorted(p for p in raw_dir.iterdir() if p.is_dir()):
            records = added = dropped = 0
            with conn.cursor() as cur:
                for f in sorted(src_dir.glob("*.jsonl")):
                    for line in f.read_text().splitlines():
                        records += 1
                        card = to_card(json.loads(line))
                        if card is None:
                            dropped += 1
                            continue
                        cur.execute(
                            """INSERT INTO cards (id,name,summary,niche_tags,source,url,
                                                  published_at,fetched_at,text)
                               VALUES (%(id)s,%(name)s,%(summary)s,%(niche_tags)s,%(source)s,
                                       %(url)s,%(published_at)s,%(fetched_at)s,%(text)s)
                               ON CONFLICT (url) DO NOTHING""", card)
                        if cur.rowcount:
                            added += 1
                        else:
                            dropped += 1  # duplicate url
                        cur.execute(
                            """INSERT INTO card_sources (card_id,platform,url,fetched_at)
                               VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                            (card["id"], card["source"], card["url"], card["fetched_at"]))
                cur.execute(
                    "INSERT INTO ingestion_runs (source,records,added,dropped) VALUES (%s,%s,%s,%s)",
                    (src_dir.name, records, added, dropped))
            conn.commit()
            print(f"{src_dir.name}: read {records}, added {added}, dropped {dropped}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw")
    ingest(Path(ap.parse_args().raw))
