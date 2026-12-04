"""Trace storage: one JSON-lines file per run under TRACE_DIR (a volume in Kubernetes)."""
import json
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_lock = threading.Lock()
_counters: dict[str, int] = {}


def trace_dir() -> Path:
    p = Path(os.getenv("TRACE_DIR", "traces"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _path(run_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", run_id)[:120]
    return trace_dir() / f"{safe}.jsonl"


def append(rec: dict[str, Any]) -> dict[str, Any]:
    """Write one trace record. Assigns step_id and ts when missing."""
    run_id = str(rec["run_id"])
    with _lock:
        path = _path(run_id)
        if run_id not in _counters:
            _counters[run_id] = sum(1 for _ in path.open()) if path.exists() else 0
        rec = dict(rec)
        if rec.get("step_id") is None:
            rec["step_id"] = _counters[run_id] + 1
        _counters[run_id] += 1
        rec.setdefault("ts", datetime.now(timezone.utc).isoformat())
        with path.open("a") as f:
            f.write(json.dumps(rec, default=str) + "\n")
    return rec


def read(run_id: str) -> list[dict[str, Any]]:
    path = _path(run_id)
    if not path.exists():
        return []
    out = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue  # a half-written last line must not break reads
    return out


def all_run_ids() -> list[str]:
    return sorted(p.stem for p in trace_dir().glob("*.jsonl"))


def reset_for_tests() -> None:
    _counters.clear()
