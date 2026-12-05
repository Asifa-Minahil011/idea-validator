import os
from pathlib import Path

import yaml

RUBRIC_DIR = Path(os.environ.get("RUBRIC_DIR", "rubrics"))
DIMS = {"demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"}


def rubric(dim: str) -> tuple[str, dict]:
    r = yaml.safe_load((RUBRIC_DIR / f"{dim}.yaml").read_text())
    return f"{dim}@v{r['version']}", r["anchors"]


def build(req) -> tuple[str, str, str]:
    ver, anchors_d = rubric(req.dimension)
    system = (f"Score the idea on {req.dimension} using rubric {ver}. Reply with JSON only: "
              '{"score": 0-5 (0.5 steps allowed), "confidence": 0-1, '
              '"evidence_ids": [ids used], "reason": "short, citing ids"}')
    anchors = "\n".join(f"{k}: {v}" for k, v in sorted(anchors_d.items()))
    ev = "\n".join(f"[{e.evidence_id}] ({e.source}) {e.name}: {e.quote}" for e in req.evidence)
    user = (f"RUBRIC ({ver}), higher is better for the student:\n{anchors}\n\n{req.profile}\n\n"
            f"IDEA: {req.idea_name}. {req.idea_text}\n\nEVIDENCE:\n{ev or '(none)'}\n\n"
            "Only cite ids listed in EVIDENCE. If no evidence supports a score, "
            "use an empty evidence_ids list and a low confidence.")
    return ver, system, user
