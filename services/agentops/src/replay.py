"""Replay a stored run using the recorded tool results (no network, no model, no cost).

    python -m src.replay run_90
    python -m src.replay run_90 --entry mypackage.orchestrator:run_from_trace

With --entry, your function is called as fn(tools, records). Inside it, call tools.call("search_kb", input)
instead of the real tool; it returns what was recorded, in order, and raises ReplayMismatch if the run asks
for a tool call that was never recorded (a sign the agent's behaviour changed).
"""
import argparse
import importlib
import json
import sys
from collections.abc import Callable
from typing import Any

from . import store


class ReplayMismatch(Exception):
    pass


class ReplayTools:
    def __init__(self, records: list[dict[str, Any]]):
        self.calls = [r for r in records if r.get("kind") == "tool_call"]
        self.pos = 0
        self.served: list[dict[str, Any]] = []

    def call(self, tool: str, input: Any = None) -> Any:
        for i in range(self.pos, len(self.calls)):
            if self.calls[i].get("tool") == tool:
                self.pos = i + 1
                rec = self.calls[i]
                self.served.append({"tool": tool, "step_id": rec.get("step_id"), "input_matches": input is None or rec.get("input") == input})
                return rec.get("output")
        raise ReplayMismatch(f"no recorded result for tool '{tool}' after position {self.pos}")


def replay(run_id: str, entry: Callable[[ReplayTools, list[dict[str, Any]]], Any] | None = None) -> dict[str, Any]:
    records = store.read(run_id)
    if not records:
        raise ReplayMismatch(f"no trace for run {run_id}")
    tools = ReplayTools(records)
    result = None
    if entry is not None:
        result = entry(tools, records)
    else:
        for r in tools.calls:  # default: walk every recorded tool call in order
            tools.call(r["tool"])
    return {
        "run_id": run_id,
        "steps": len(records),
        "tool_calls_replayed": len(tools.served),
        "tool_calls_recorded": len(tools.calls),
        "total_cost_usd": round(sum(r.get("cost_usd") or 0 for r in records), 6),
        "network_calls_made": 0,
        "entry_result": result,
    }


def _load(spec: str) -> Callable[..., Any]:
    mod, _, fn = spec.partition(":")
    return getattr(importlib.import_module(mod), fn)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Replay a stored run from recorded tool results")
    ap.add_argument("run_id")
    ap.add_argument("--entry", help="module:function taking (tools, records)")
    args = ap.parse_args(argv)
    try:
        out = replay(args.run_id, _load(args.entry) if args.entry else None)
    except ReplayMismatch as e:
        print(f"REPLAY FAILED: {e}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
