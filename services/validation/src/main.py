"""M9 service shell: liveness and readiness only.

The scoring logic (scorers.py) is a library. No HTTP scoring endpoint exists because no
contract for one has been agreed (M10 owns POST /score, M3 owns orchestration).
"""

from fastapi import FastAPI, HTTPException

from .rubrics import default_rubric_path, load_rubrics

app = FastAPI(title="M9 Validation Agents")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "alive"}


@app.get("/ready")
def ready() -> dict[str, str]:
    """Ready only when the versioned rubric file loads and passes validation."""
    try:
        rubrics = load_rubrics()
    except (OSError, ValueError) as exc:
        raise HTTPException(503, f"rubrics unavailable ({default_rubric_path()}): {exc}") from exc
    return {"status": "ready", "rubric_version": str(rubrics["version"])}
