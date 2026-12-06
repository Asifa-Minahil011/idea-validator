# ruff: noqa: SIM115  # one-off offline data scripts
"""Flag labels likely to be wrong. Writes data/finetune/flagged.json."""
import json
import re

test = set(json.load(open("data/finetune/test_ideas.json")))
rows = [json.loads(l) for l in open("data/finetune/labels.jsonl")]
flags = []
for r in rows:
    if r["idea_id"] in test:
        continue
    s, lab = r["label"]["score"], r["label"]
    why = []
    if r["dimension"] in ("competition", "differentiation", "learning") and s <= 1 \
            and not lab["evidence_ids"] and re.search(r"no (direct )?(competitor )?evidence", lab["reason"], re.IGNORECASE):
        why.append("no-evidence scored low on a non-evidence dimension")
    if r["dimension"] == "competition" and s == 0 and not lab["evidence_ids"]:
        why.append("competition 0 without citations")
    if s >= 4 and r["dimension"] == "demand_pain" and len(lab["evidence_ids"]) < 3:
        why.append("high demand with fewer than 3 cited sources")
    if why:
        flags.append({"idea_id": r["idea_id"], "dimension": r["dimension"], "score": s, "why": why})
json.dump(flags, open("data/finetune/flagged.json", "w"), indent=1)
print(len(flags), "flagged of", len([r for r in rows if r["idea_id"] not in test]), "training-pool labels")
