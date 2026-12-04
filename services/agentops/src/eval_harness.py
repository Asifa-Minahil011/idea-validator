"""Evaluation harness: runs the system on a labelled set and scores the verdicts.

Reports agreement, a confusion matrix, false GOs (reported separately: calling GO on an idea the human
marked NO-GO is worse than missing a good idea) and behaviour checks (evidence cited, budget kept).

Runs as a Kubernetes Job and nightly from Jenkins. The LAST line it prints is one JSON object, which
scripts/check_eval.sh compares with eval/baseline.json.

Labelled set (JSON lines): {"id","idea","profile":{...},"human_verdict","labelled_by"}
Never use this set to train the scoring model.
"""
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

LABELS = ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]


def load_set(path: str) -> list[dict[str, Any]]:
    rows = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            rows.append(json.loads(line))
    return rows


def confusion(pairs: list[tuple[str, str]]) -> dict[str, dict[str, int]]:
    """matrix[human][predicted] = count"""
    m = {h: {p: 0 for p in LABELS} for h in LABELS}
    for human, pred in pairs:
        if human in m and pred in m[human]:
            m[human][pred] += 1
    return m


def summarise(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    n = len(pairs)
    agree = sum(1 for h, p in pairs if h == p)
    false_go = sum(1 for h, p in pairs if p == "GO" and h in ("NO-GO", "PIVOT", "INSUFFICIENT_EVIDENCE"))
    hard_false_go = sum(1 for h, p in pairs if p == "GO" and h == "NO-GO")
    missed_go = sum(1 for h, p in pairs if h == "GO" and p != "GO")
    return {
        "n": n,
        "agreement": round(agree / n, 4) if n else 0.0,
        "false_go": false_go,
        "false_go_on_human_nogo": hard_false_go,
        "missed_go": missed_go,
        "confusion": confusion(pairs),
    }


class Client:
    def __init__(self, base: str):
        self.http = httpx.Client(base_url=base.rstrip("/"), timeout=30)
        self.token = ""

    def _h(self) -> dict[str, str]:
        return {"authorization": f"Bearer {self.token}"} if self.token else {}

    def register(self) -> None:
        email = f"eval-{int(time.time())}@example.com"
        r = self.http.post("/auth/register", json={"email": email, "password": "evaluation-pass-1"})
        r.raise_for_status()
        self.token = r.json()["token"]

    def set_profile(self, p: dict[str, Any]) -> None:
        body = {
            "skills": p.get("skills", []),
            "hours_per_week": p.get("hours_per_week", 10),
            "weeks_available": p.get("weeks_available", 12),
            "team_size": p.get("team_size", 1),
            "compute": p.get("compute", "laptop"),
            "goal": p.get("goal", "course_project"),
            "interests": p.get("interests", []),
        }
        self.http.put("/profile", json=body, headers=self._h()).raise_for_status()

    def validate(self, idea: str, timeout: float = 90) -> dict[str, Any]:
        r = self.http.post("/validate", json={"idea": idea}, headers=self._h())
        r.raise_for_status()
        run_id = r.json()["run_id"]
        end = time.time() + timeout
        while time.time() < end:
            s = self.http.get(f"/runs/{run_id}", headers=self._h()).json()
            if s.get("status") == "done":
                return {"run_id": run_id, "result": s["result"]}
            if s.get("status") == "error":
                break
            if s.get("status") == "waiting":  # the harness always declines extra spend
                self.http.post(f"/runs/{run_id}/approve", json={"decision": "decline"}, headers=self._h())
            time.sleep(0.5)
        return {"run_id": run_id, "result": None}


def run(gateway: str, agentops: str | None, eval_set: str, out_dir: str) -> dict[str, Any]:
    rows = load_set(eval_set)
    client = Client(gateway)
    client.register()
    budget = float(os.getenv("RUN_BUDGET_USD", "0.10"))
    pairs: list[tuple[str, str]] = []
    cited = scored = within = traced = 0
    details = []
    for row in rows:
        client.set_profile(row.get("profile", {}))
        out = client.validate(row["idea"])
        res = out["result"] or {}
        pred = res.get("verdict", "ERROR")
        pairs.append((row["human_verdict"], pred))
        for s in res.get("scores", []):
            scored += 1
            if s.get("evidence_ids"):
                cited += 1
        if agentops:
            try:
                t = httpx.get(f"{agentops.rstrip('/')}/runs/{out['run_id']}/trace", timeout=10).json()
                cost = sum((r.get("cost_usd") or 0) for r in t.get("records", []))
                traced += 1
                within += 1 if cost <= budget else 0
            except Exception:  # noqa: BLE001, S110
                pass
        details.append({"id": row.get("id"), "human": row["human_verdict"], "predicted": pred, "run_id": out["run_id"]})
    summary = summarise(pairs)
    summary["behaviour"] = {
        "evidence_cited_rate": round(cited / scored, 4) if scored else None,
        "within_budget_rate": round(within / traced, 4) if traced else None,
    }
    summary["generated_at"] = datetime.now(UTC).isoformat()
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / f"eval-{int(time.time())}.json").write_text(json.dumps({**summary, "details": details}, indent=2))
    return summary


def main() -> int:
    summary = run(
        os.getenv("GATEWAY_URL", "http://gateway:8000"),
        os.getenv("AGENTOPS_URL", "http://localhost:8000"),
        os.getenv("EVAL_SET", "eval/labelled.sample.jsonl"),
        os.getenv("EVAL_OUT", "eval/results"),
    )
    print(json.dumps(summary))  # LAST line: parsed by scripts/check_eval.sh
    return 0


if __name__ == "__main__":
    sys.exit(main())
