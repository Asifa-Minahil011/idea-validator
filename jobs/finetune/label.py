# ruff: noqa: SIM115  # one-off offline data scripts
"""Draft labels with a hosted model using the rubrics. Writes data/finetune/labels.jsonl.
Resumable: skips (idea, dimension) pairs already labelled."""
import json
import os
import re
import time
from pathlib import Path

import httpx
import yaml

KEY = os.environ["GROQ_API_KEY"]
MODEL = os.environ.get("LABEL_MODEL", "openai/gpt-oss-120b")
DIMS = ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
PROFILE = "Student profile: 10 hours/week for 12 weeks, team of 2, laptop only, goal portfolio."
OUT = Path("data/finetune/labels.jsonl")


def ask(system: str, user: str) -> str:
    time.sleep(15)  # stay under the free-tier rate limit
    r = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions", timeout=90,
        headers={"Authorization": f"Bearer {KEY}"},
        json={"model": MODEL, "max_tokens": 1200, "temperature": 0.2,
              "reasoning_effort": "low",
              "messages": [{"role": "system", "content": system},
                           {"role": "user", "content": user}]})
    if r.status_code >= 400:
        print(r.status_code, r.text[:300])
    if r.status_code in (429, 503):
        time.sleep(30)  # rate limited or overloaded: wait, then the retry loop tries again
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"] or ""


def build(idea: dict, dim: str):
    rub = yaml.safe_load(open(f"rubrics/{dim}.yaml"))
    ver = f"{dim}@v{rub['version']}"
    system = (f"Score the idea on {dim} using rubric {ver}. Reply with JSON only: "
              '{"score": 0-5 (0.5 steps allowed), "confidence": 0-1, '
              '"evidence_ids": [ids used], "reason": "short, citing ids"}')
    anchors = "\n".join(f"{k}: {v}" for k, v in sorted(rub["anchors"].items()))
    ev = "\n".join(f"[{e['evidence_id']}] ({e['source']}) {e['name']}: {e['quote']}"
                   for e in idea["evidence"])
    user = (f"RUBRIC ({ver}), higher is better for the student:\n{anchors}\n\n{PROFILE}\n\n"
            f"IDEA: {idea['name']}. {idea['text']}\n\nEVIDENCE:\n{ev or '(none)'}\n\n"
            "Only cite ids listed in EVIDENCE. If no evidence supports a score, "
            "use an empty evidence_ids list and a low confidence.")
    return ver, system, user


def parse(text: str, valid: set[str]):
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
        ok = (0 <= float(d["score"]) <= 5 and 0 <= float(d["confidence"]) <= 1
              and isinstance(d["evidence_ids"], list) and set(d["evidence_ids"]) <= valid
              and isinstance(d["reason"], str))
        return d if ok else None
    except (ValueError, KeyError, TypeError):
        return None


done = set()
if OUT.exists():
    for line in OUT.read_text().splitlines():
        r = json.loads(line)
        done.add((r["idea_id"], r["dimension"]))
ideas = [json.loads(l) for l in open("data/finetune/evidenced.jsonl")]
with OUT.open("a") as f:
    for idea in ideas:
        valid = {e["evidence_id"] for e in idea["evidence"]}
        for dim in DIMS:
            if (idea["idea_id"], dim) in done:
                continue
            ver, system, user = build(idea, dim)
            result = None
            for _ in range(2):  # one retry on invalid output
                try:
                    result = parse(ask(system, user), valid)
                except httpx.HTTPError as e:
                    print("api error:", e)
                if result:
                    break
            if not result:
                print("skipped", idea["idea_id"], dim)
                continue
            f.write(json.dumps({"idea_id": idea["idea_id"], "dimension": dim, "rubric": ver,
                                "system": system, "user": user, "label": result,
                                "checked": False}) + "\n")
            f.flush()
        print("done", idea["idea_id"])
