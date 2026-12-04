"""Prompt and rubric registry. The files live in git (prompts/, rubrics/); this reports their versions so each
verdict can record which ones it used. A change to a file changes its hash, which means a new version and a
new evaluation."""
import hashlib
import os
import re
from pathlib import Path
from typing import Any

EXTS = {".yaml", ".yml", ".md", ".txt", ".json"}


def _dirs() -> list[Path]:
    raw = os.getenv("REGISTRY_DIRS", "prompts,rubrics")
    return [Path(x.strip()) for x in raw.split(",") if x.strip()]


def scan() -> list[dict[str, Any]]:
    items = []
    for d in _dirs():
        if not d.exists():
            continue
        for p in sorted(d.rglob("*")):
            if not p.is_file() or p.suffix not in EXTS:
                continue
            text = p.read_text(errors="ignore")
            m = re.search(r"^version:\s*([\w.@-]+)", text, re.MULTILINE)
            items.append(
                {
                    "kind": d.name,
                    "name": p.stem,
                    "path": str(p),
                    "declared_version": m.group(1) if m else None,
                    "sha256": hashlib.sha256(text.encode()).hexdigest()[:12],
                }
            )
    return items


def combined_version() -> str:
    """One short id for the whole set; goes into every verdict as versions.rubrics / versions.prompts."""
    h = hashlib.sha256("".join(f"{i['path']}:{i['sha256']}" for i in scan()).encode()).hexdigest()[:8]
    return f"reg-{h}"
