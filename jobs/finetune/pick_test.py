# ruff: noqa: SIM115  # one-off offline data scripts
"""Choose ~12 whole ideas as the test set. Reuses existing human_scores from check.json,
exports the remaining (idea, dimension) pairs to check. Writes data/finetune/test_ideas.json,
check2.json and to_check2.md."""
import json
from collections import defaultdict

labels = [json.loads(l) for l in open("data/finetune/labels.jsonl")]
by_key = {(r["idea_id"], r["dimension"]): r for r in labels}
checked = {}
for it in json.load(open("data/finetune/check.json")):
    checked[(it["idea_id"], it["dimension"])] = it

idea_dims = defaultdict(set)
for r in labels:
    idea_dims[r["idea_id"]].add(r["dimension"])
DIMS = {"demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"}
complete = [i for i, d in idea_dims.items() if d == DIMS]   # ideas with all six labels
have = lambda i: sum(1 for d in DIMS if (i, d) in checked)
complete.sort(key=lambda i: -have(i))
test = complete[:12]
json.dump(test, open("data/finetune/test_ideas.json", "w"), indent=1)

todo, n = [], 0
with open("data/finetune/to_check2.md", "w") as f:
    for i in test:
        for d in sorted(DIMS):
            if (i, d) in checked:
                continue
            r = by_key[(i, d)]
            n += 1
            todo.append({"n": n, "idea_id": i, "dimension": d,
                         "model_score": r["label"]["score"], "human_score": None, "note": ""})
            f.write(f"## {n}. {d} (model score {r['label']['score']})\n\n{r['user']}\n\n"
                    f"MODEL REASON: {r['label']['reason']}\nMODEL CITED: {r['label']['evidence_ids']}\n\n---\n\n")
json.dump(todo, open("data/finetune/check2.json", "w"), indent=1)
reused = sum(have(i) for i in test)
print(f"{len(test)} test ideas; {reused} hand-checks reused; {len(todo)} still to check")
print("complete ideas available:", len(complete), "of", len(idea_dims))
