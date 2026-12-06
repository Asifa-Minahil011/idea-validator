# ruff: noqa: SIM115, PERF102  # one-off offline data scripts
"""Export labels for hand-checking. Writes data/finetune/to_check.md and check.json.
Samples evenly across dimensions and score levels so 3s and low scores are not ignored."""
import json
import random
from collections import defaultdict

random.seed(11)
rows = [json.loads(l) for l in open("data/finetune/labels.jsonl")]
by_dim = defaultdict(list)
for r in rows:
    by_dim[r["dimension"]].append(r)

picked = []
for dim, items in by_dim.items():
    by_score = defaultdict(list)
    for r in items:
        by_score[round(r["label"]["score"])].append(r)
    pool, i = [], 0
    levels = sorted(by_score)
    while len(pool) < 12 and any(by_score[l] for l in levels):
        lvl = levels[i % len(levels)]
        if by_score[lvl]:
            pool.append(by_score[lvl].pop(random.randrange(len(by_score[lvl]))))
        i += 1
    picked += pool

check = []
with open("data/finetune/to_check.md", "w") as f:
    for n, r in enumerate(picked, 1):
        check.append({"n": n, "idea_id": r["idea_id"], "dimension": r["dimension"],
                      "model_score": r["label"]["score"], "human_score": None, "note": ""})
        f.write(f"## {n}. {r['dimension']}  (model score {r['label']['score']})\n\n")
        f.write(r["user"] + "\n\n")
        f.write(f"MODEL REASON: {r['label']['reason']}\n")
        f.write(f"MODEL CITED: {r['label']['evidence_ids']}\n\n---\n\n")
json.dump(check, open("data/finetune/check.json", "w"), indent=1)
print(f"exported {len(picked)} labels to data/finetune/to_check.md")
