"""Generate schemas/verdict.schema.json from the Pydantic models.

Run from services/verdict:  python -m src.export_schema
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic.json_schema import models_json_schema

from .models import VerdictRequest, VerdictResponse, WhatIfRequest, WhatIfResponse

SCHEMA_PATH = Path(__file__).resolve().parents[3] / "schemas" / "verdict.schema.json"


def build_schema() -> dict[str, Any]:
    _, schema = models_json_schema(
        [
            (m, "validation")
            for m in (VerdictRequest, VerdictResponse, WhatIfRequest, WhatIfResponse)
        ],
        title="M11 Verdict Engine schemas",
    )
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    return schema


def render() -> str:
    return json.dumps(build_schema(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    SCHEMA_PATH.write_text(render(), encoding="utf-8")
    print(f"wrote {SCHEMA_PATH}")
