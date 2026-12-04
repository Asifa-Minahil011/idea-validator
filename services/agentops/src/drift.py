"""Drift reports, produced after each ingestion: data freshness, niche coverage, verdict distribution shift."""
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from . import stats

STALE_DAYS = float(os.getenv("DRIFT_STALE_DAYS", "7"))
MIN_NICHE_CARDS = int(os.getenv("DRIFT_MIN_NICHE_CARDS", "20"))
SHIFT_THRESHOLD = float(os.getenv("DRIFT_SHIFT_THRESHOLD", "0.2"))
VERDICT_LABELS = ["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]


def drift_dir() -> Path:
    p = Path(os.getenv("DRIFT_DIR", "drift"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def record_ingestion(rec: dict[str, Any]) -> dict[str, Any]:
    rec = {**rec, "recorded_at": datetime.now(timezone.utc).isoformat()}
    with (drift_dir() / "ingestion.jsonl").open("a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def _ingestions() -> list[dict[str, Any]]:
    p = drift_dir() / "ingestion.jsonl"
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def distribution(counts: dict[str, int]) -> dict[str, float]:
    total = sum(counts.get(k, 0) for k in VERDICT_LABELS)
    return {k: (counts.get(k, 0) / total if total else 0.0) for k in VERDICT_LABELS}


def total_variation(p: dict[str, float], q: dict[str, float]) -> float:
    """0 = identical distributions, 1 = completely different."""
    return round(0.5 * sum(abs(p.get(k, 0) - q.get(k, 0)) for k in VERDICT_LABELS), 4)


def save_baseline() -> dict[str, Any]:
    counts = stats.compute()["verdicts"]
    base = {"counts": counts, "saved_at": datetime.now(timezone.utc).isoformat()}
    (drift_dir() / "verdict_baseline.json").write_text(json.dumps(base))
    return base


def _days_old(iso_day: str | None) -> float | None:
    if not iso_day:
        return None
    try:
        d = date.fromisoformat(iso_day[:10])
    except ValueError:
        return None
    return (datetime.now(timezone.utc).date() - d).days


def report() -> dict[str, Any]:
    ing = _ingestions()
    # latest record per source
    latest: dict[str, dict[str, Any]] = {}
    for r in ing:
        latest[str(r.get("source", "unknown"))] = r
    freshness = {}
    for src, r in latest.items():
        age = _days_old(r.get("newest_card_date"))
        freshness[src] = {
            "newest_card_date": r.get("newest_card_date"),
            "age_days": age,
            "stale": age is not None and age > STALE_DAYS,
            "last_ingestion": r.get("recorded_at"),
            "added": r.get("added"),
            "dropped": r.get("dropped"),
        }
    niche_counts: dict[str, int] = {}
    if ing:
        niche_counts = dict(ing[-1].get("niche_counts") or {})
    thin = sorted(n for n, c in niche_counts.items() if c < MIN_NICHE_CARDS)
    total_cards = ing[-1].get("total_cards") if ing else None

    cur_counts = stats.compute()["verdicts"]
    base_path = drift_dir() / "verdict_baseline.json"
    shift = None
    if base_path.exists():
        base = json.loads(base_path.read_text())
        shift = total_variation(distribution(base["counts"]), distribution(cur_counts))
    flags = []
    flags += [f"source {s} is stale" for s, f in freshness.items() if f["stale"]]
    flags += [f"niche '{n}' has fewer than {MIN_NICHE_CARDS} cards" for n in thin]
    if shift is not None and shift > SHIFT_THRESHOLD:
        flags.append(f"verdict distribution shifted by {shift} (threshold {SHIFT_THRESHOLD})")
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ingestions_recorded": len(ing),
        "total_cards": total_cards,
        "freshness": freshness,
        "niche_coverage": {"niches": len(niche_counts), "thin_niches": thin, "counts": niche_counts},
        "verdict_distribution": {
            "current_counts": cur_counts,
            "baseline_saved": base_path.exists(),
            "shift_total_variation": shift,
            "threshold": SHIFT_THRESHOLD,
        },
        "flags": flags,
        "status": "drift" if flags else "ok",
    }
