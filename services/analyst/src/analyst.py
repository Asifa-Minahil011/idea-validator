"""M7: cluster cards into niches, build monthly series, label trends, list gaps.
Re-runnable: it rebuilds the niche tables each time."""
import argparse
import os
import re
from collections import defaultdict
from datetime import date

import numpy as np
import psycopg
from qdrant_client import QdrantClient
from sklearn.cluster import MiniBatchKMeans
from sklearn.feature_extraction.text import TfidfVectorizer

from .trend import label, slope

DSN = os.environ["DATABASE_URL"]
QDRANT = os.environ.get("QDRANT_URL", "http://localhost:6333")
COMPLAINT = re.compile(
    r"\b(wish|frustrat\w*|annoying|tedious|painful|struggl\w*|too slow|slow|missing|"
    r"no way to|hate|too expensive|pain point)\b", re.IGNORECASE)

SCHEMA = """
CREATE TABLE IF NOT EXISTS niches (
    id int PRIMARY KEY, name text NOT NULL, size int NOT NULL,
    trend_slope double precision, label text, gap_score double precision);
CREATE TABLE IF NOT EXISTS niche_stats (
    niche_id int, month text, launches int DEFAULT 0, mentions int DEFAULT 0,
    PRIMARY KEY (niche_id, month));
CREATE TABLE IF NOT EXISTS gaps (
    id serial PRIMARY KEY, niche_id int, card_id text, snippet text);
ALTER TABLE cards ADD COLUMN IF NOT EXISTS niche_id int;
"""


def months_back(n: int) -> list[str]:
    """The last n complete months, oldest first."""
    y, m, out = date.today().year, date.today().month, []
    for _ in range(n):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        out.append(f"{y:04d}-{m:02d}")
    return out[::-1]


def load_vectors() -> dict[str, list[float]]:
    qc, vecs, offset = QdrantClient(url=QDRANT), {}, None
    while True:
        pts, offset = qc.scroll("chunks", limit=500, with_vectors=True,
                                with_payload=["chunk_id", "card_id"], offset=offset)
        for p in pts:
            if p.payload["chunk_id"].endswith("#c0"):  # one vector per card
                vecs[p.payload["card_id"]] = p.vector
        if offset is None:
            return vecs


def run(k: int) -> None:
    window = months_back(6)
    vecs = load_vectors()
    with psycopg.connect(DSN) as conn:
        rows = [r for r in conn.execute(
            "SELECT id, source, name, text, published_at FROM cards").fetchall() if r[0] in vecs]
        X = np.array([vecs[r[0]] for r in rows])
        cl = [int(c) for c in MiniBatchKMeans(n_clusters=k, random_state=42, n_init=3).fit_predict(X)]

        docs = defaultdict(list)
        for r, c in zip(rows, cl):
            docs[c].append(r[3])
        ids = sorted(docs)
        tfidf = TfidfVectorizer(stop_words="english", token_pattern=r"[A-Za-z]{3,}",
                                max_df=0.4, min_df=2)
        M = tfidf.fit_transform([" ".join(docs[c]) for c in ids])
        terms = np.array(tfidf.get_feature_names_out())
        names = {c: " / ".join(terms[np.argsort(M[i].toarray()[0])[::-1][:3]])
                 for i, c in enumerate(ids)}

        series: defaultdict = defaultdict(lambda: defaultdict(lambda: [0, 0]))
        complaints = defaultdict(list)
        for r, c in zip(rows, cl):
            if r[4] is not None:
                series[c][r[4].strftime("%Y-%m")][1 if r[1] == "devto" else 0] += 1
            if COMPLAINT.search(r[3]):
                complaints[c].append((r[0], r[3][:240]))

        sizes = {c: len(docs[c]) for c in ids}
        median = float(np.median(list(sizes.values())))
        conn.execute(SCHEMA)
        for t in ("gaps", "niche_stats", "niches"):
            conn.execute(f"DELETE FROM {t}")
        conn.execute("UPDATE cards SET niche_id = NULL")
        summary = []
        for c in ids:
            nid = c + 1
            counts = [sum(series[c].get(m, [0, 0])) for m in window]
            s = slope(counts)
            lab = label(s, sizes[c], median)
            gap = len(complaints[c]) / sizes[c]
            conn.execute("INSERT INTO niches VALUES (%s,%s,%s,%s,%s,%s)",
                         (nid, names[c], sizes[c], s, lab, gap))
            for mo, (launch, ment) in series[c].items():
                conn.execute("INSERT INTO niche_stats VALUES (%s,%s,%s,%s)", (nid, mo, launch, ment))
            for card_id, snippet in complaints[c][:5]:
                conn.execute("INSERT INTO gaps (niche_id,card_id,snippet) VALUES (%s,%s,%s)",
                             (nid, card_id, snippet))
            summary.append((s, lab, sizes[c], names[c]))
        conn.cursor().executemany("UPDATE cards SET niche_id=%s WHERE id=%s",
                                  [(c + 1, r[0]) for r, c in zip(rows, cl)])
        conn.commit()
    for s, lab, size, name in sorted(summary, reverse=True):
        print(f"{lab:9} slope {s:+.2f}  size {size:4}  {name}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=30)
    run(ap.parse_args().k)
