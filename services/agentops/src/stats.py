"""Dashboard numbers computed from the stored traces."""
from collections import Counter, defaultdict
from typing import Any

from . import store


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    return round(s[min(len(s) - 1, int(0.95 * len(s)))], 1)


def verdicts_from_traces() -> list[str]:
    """A verdict is recorded by the gateway / engine as a decision with tool == 'verdict'."""
    out = []
    for run_id in store.all_run_ids():
        for r in store.read(run_id):
            if r.get("tool") == "verdict" and r.get("kind") == "decision":
                o = r.get("output")
                if isinstance(o, dict) and o.get("verdict"):
                    out.append(str(o["verdict"]))
    return out


def compute() -> dict[str, Any]:
    runs = store.all_run_ids()
    total_cost = 0.0
    latencies: dict[str, list[float]] = defaultdict(list)
    cache_total = cache_hits = fallbacks = approvals = blocked = records = 0
    run_costs: list[float] = []
    verdicts: Counter[str] = Counter()
    for run_id in runs:
        rc = 0.0
        for r in store.read(run_id):
            records += 1
            rc += r.get("cost_usd") or 0
            if r.get("latency_ms") is not None and r.get("agent"):
                latencies[r["agent"]].append(float(r["latency_ms"]))
            if r.get("cache_hit") is not None:
                cache_total += 1
                cache_hits += 1 if r["cache_hit"] else 0
            if r.get("fallback"):
                fallbacks += 1
            inp = r.get("input")
            if isinstance(inp, dict) and inp.get("type") == "approval_request":
                approvals += 1
            if r.get("tool") == "injection_blocked":
                blocked += 1
            if r.get("tool") == "verdict" and isinstance(r.get("output"), dict) and r["output"].get("verdict"):
                verdicts[str(r["output"]["verdict"])] += 1
        total_cost += rc
        run_costs.append(rc)
    n_verdicts = sum(verdicts.values())
    return {
        "runs": len(runs),
        "records": records,
        "total_cost_usd": round(total_cost, 6),
        "cost_per_verdict_usd": round(total_cost / n_verdicts, 6) if n_verdicts else None,
        "verdicts": dict(verdicts),
        "latency_ms_per_agent": {
            a: {"avg": round(sum(v) / len(v), 1), "p95": _p95(v), "n": len(v)} for a, v in sorted(latencies.items())
        },
        "cache_hit_rate": round(cache_hits / cache_total, 3) if cache_total else None,
        "fallbacks": fallbacks,
        "approvals": approvals,
        "blocked_injections": blocked,
    }
