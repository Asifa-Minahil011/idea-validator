"""Budget limits per run (tokens, pages, steps, cost). The orchestrator and tool layer call /budget/check
before spending; over budget means stop or ask the user."""
import json
import os
from typing import Any

from . import store

DEFAULTS = {"max_tokens": 60000, "max_pages": 40, "max_steps": 60, "max_cost_usd": 0.10}
PAGE_TOOLS = {"fetch", "fetch_page", "fetch_url"}


def limits() -> dict[str, float]:
    path = os.getenv("BUDGETS_PATH", "")
    if path and os.path.exists(path):
        try:
            with open(path) as f:
                return {**DEFAULTS, **json.load(f)}
        except (OSError, json.JSONDecodeError):
            pass
    return dict(DEFAULTS)


def usage(run_id: str) -> dict[str, float]:
    recs = store.read(run_id)
    return {
        "tokens": sum((r.get("tokens_in") or 0) + (r.get("tokens_out") or 0) for r in recs),
        "pages": sum(1 for r in recs if r.get("kind") == "tool_call" and r.get("tool") in PAGE_TOOLS),
        "steps": len(recs),
        "cost_usd": round(sum(r.get("cost_usd") or 0 for r in recs), 6),
    }


def check(run_id: str, tokens: int = 0, pages: int = 0, steps: int = 0, cost_usd: float = 0.0) -> dict[str, Any]:
    """Would spending this much more stay inside the budget?"""
    lim = limits()
    used = usage(run_id)
    proposed = {"tokens": tokens, "pages": pages, "steps": steps, "cost_usd": cost_usd}
    caps = {"tokens": lim["max_tokens"], "pages": lim["max_pages"], "steps": lim["max_steps"], "cost_usd": lim["max_cost_usd"]}
    exceeded = [k for k in caps if used[k] + proposed[k] > caps[k]]
    return {
        "ok": not exceeded,
        "exceeded": exceeded,
        "used": used,
        "limits": caps,
        "remaining": {k: round(caps[k] - used[k], 6) for k in caps},
        "action": "continue" if not exceeded else "stop_and_ask_user",
    }
