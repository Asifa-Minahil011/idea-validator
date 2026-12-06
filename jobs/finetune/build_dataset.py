# ruff: noqa: SIM115  # one-off offline data scripts
"""Build train/val/test jsonl (chat format), split BY IDEA. Output goes to jobs/finetune/data/."""
import json
import random
from collections import defaultdict
from pathlib import Path

import yaml

random.seed(5)
labels = [json.loads(l) for l in open("data/finetune/labels.jsonl")]
test_ideas = set(json.load(open("data/finetune/test_ideas.json")))
flagged = {(f["idea_id"], f["dimension"]) for f in json.load(open("data/finetune/flagged.json"))}

human = {}
for fn in ("check.json", "check2.json"):
    for it in json.load(open(f"data/finetune/{fn}")):
        if it["human_score"] is None:
            raise SystemExit(f"{fn} item {it['n']} has no human_score. Finish the hand-check first.")
        human[(it["idea_id"], it["dimension"])] = it["human_score"]

anchors = {d: yaml.safe_load(open(f"rubrics/{d}.yaml"))["anchors"]
           for d in ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")}


def record(r, score, corrected, checked):
    lab = dict(r["label"])
    if corrected:
        lab["score"] = score
        lab["reason"] = f"Matches rubric level {round(score)}: {anchors[r['dimension']][round(score)]}"
        lab["confidence"] = min(lab["confidence"], 0.8)
    else:
        lab["score"] = score
    return {"idea_id": r["idea_id"], "dimension": r["dimension"], "checked": checked,
            "messages": [{"role": "system", "content": r["system"]},
                         {"role": "user", "content": r["user"]},
                         {"role": "assistant", "content": json.dumps(
                             {k: lab[k] for k in ("score", "confidence", "evidence_ids", "reason")},
                             ensure_ascii=False)}]}


test, train = [], []
for r in labels:
    key = (r["idea_id"], r["dimension"])
    model_score = r["label"]["score"]
    if r["idea_id"] in test_ideas:
        if key in human:
            test.append(record(r, human[key], human[key] != model_score, True))
        continue
    if key in human:                       # hand-corrected label on a non-test idea
        train.append(record(r, human[key], human[key] != model_score, True))
    elif key not in flagged:
        train.append(record(r, model_score, False, False))

ideas = sorted({t["idea_id"] for t in train})
random.shuffle(ideas)
val_ideas = set(ideas[: max(3, len(ideas) // 10)])
val = [t for t in train if t["idea_id"] in val_ideas]
train = [t for t in train if t["idea_id"] not in val_ideas]
assert not ({t["idea_id"] for t in train} & {t["idea_id"] for t in test}), "idea leak"
assert not ({t["idea_id"] for t in val} & {t["idea_id"] for t in test}), "idea leak"

out = Path("jobs/finetune/data")
out.mkdir(exist_ok=True)
for name, rows in (("train", train), ("val", val), ("test", test)):
    with open(out / f"{name}.jsonl", "w") as f:
        f.writelines(json.dumps(t, ensure_ascii=False) + "\n" for t in rows)
dims = lambda rows: dict(sorted(defaultdict(int, {d: sum(1 for t in rows if t['dimension'] == d) for d in anchors}).items()))
lvl = lambda rows: dict(sorted(defaultdict(int, {k: sum(1 for t in rows if round(json.loads(t['messages'][2]['content'])['score']) == k) for k in range(6)}).items()))
print(f"train {len(train)} ({len({t['idea_id'] for t in train})} ideas), "
      f"val {len(val)}, test {len(test)} ({len({t['idea_id'] for t in test})} ideas)")
print("train levels:", lvl(train))
print("test levels: ", lvl(test))
