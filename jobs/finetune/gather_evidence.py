"""For each picked idea, retrieve evidence with M6 /search. Writes data/finetune/evidenced.jsonl."""
import json
import os

import httpx

KB = os.environ.get("KB_URL", "http://localhost:8002")
out = []
for line in open("data/finetune/ideas.jsonl"):
    idea = json.loads(line)
    r = httpx.post(f"{KB}/search", json={"query": f"{idea['name']} {idea['text'][:150]}", "k": 6},
                   timeout=60)
    r.raise_for_status()
    # drop the idea's own card so it cannot be its own evidence
    ev = [e for e in r.json()["results"] if e["card_id"] != idea["idea_id"]][:5]
    idea["evidence"] = ev
    out.append(idea)
with open("data/finetune/evidenced.jsonl", "w") as f:
    for o in out:
        f.write(json.dumps(o) + "\n")
print(f"gathered evidence for {len(out)} ideas; avg {sum(len(o['evidence']) for o in out)/len(out):.1f} items")
