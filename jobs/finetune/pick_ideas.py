# one-off offline data scripts
"""Pick ideas (cards) for the training set, spread across niches. Writes data/finetune/ideas.jsonl."""
import json
import os
import random

import psycopg

random.seed(7)
with psycopg.connect(os.environ["DATABASE_URL"]) as c:
    rows = c.execute(
        "SELECT id, name, source, niche_id, text FROM cards "
        "WHERE length(text) > 120 AND niche_id IS NOT NULL").fetchall()
by_niche: dict[int, list] = {}
for r in rows:
    by_niche.setdefault(r[3], []).append(r)
picked = []
niches = sorted(by_niche)
random.shuffle(niches)
for n in (niches * 3)[:80]:  # round-robin over niches
    pool = [r for r in by_niche[n] if r[0] not in {p[0] for p in picked}]
    if pool:
        picked.append(random.choice(pool))
picked = picked[:60]
os.makedirs("data/finetune", exist_ok=True)
with open("data/finetune/ideas.jsonl", "w") as f:
    for r in picked:
        f.write(json.dumps({"idea_id": r[0], "name": r[1], "source": r[2],
                            "niche_id": r[3], "text": r[4][:600]}) + "\n")
print(f"picked {len(picked)} ideas")
