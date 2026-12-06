import logging
import time

from fastapi import FastAPI, HTTPException

from . import backends
from .prompt import DIMS, build
from .schema import ScoreRequest

log = logging.getLogger("scorer")
app = FastAPI(title="M10 Scoring Model")
STATS = {"requests": 0, "local_ok": 0, "retries": 0, "fallbacks": 0, "failures": 0}
MODEL_NAME = "scorer-lora@v1"
HOSTED_NAME = "hosted-fallback"


@app.get("/health")
def health():
    return {"status": "alive"}


@app.get("/ready")
def ready():
    import os
    from pathlib import Path
    if not Path(os.environ.get("ADAPTER_PATH", "models/lora-adapter")).exists() \
            and not os.environ.get("GROQ_API_KEY"):
        raise HTTPException(503, "no adapter and no hosted key")
    return {"status": "ready"}


@app.get("/metrics")
def metrics():
    return STATS


@app.post("/score")
def score(req: ScoreRequest):
    if req.dimension not in DIMS:
        raise HTTPException(422, f"unknown dimension {req.dimension}")
    STATS["requests"] += 1
    t0 = time.time()
    ver, system, user = build(req)
    valid = {e.evidence_id for e in req.evidence}

    result, model = None, MODEL_NAME
    for attempt in range(2):                         # one try plus one retry
        try:
            result = backends.parse_valid(backends.local_generate(system, user), valid)
        except Exception as e:  # noqa: BLE001
            log.warning("local model error: %s", e)
        if result:
            STATS["local_ok"] += 1
            break
        STATS["retries"] += attempt == 0
    if result is None:                               # fall back and log it
        STATS["fallbacks"] += 1
        log.warning("fallback to hosted model for %s", req.dimension)
        model = HOSTED_NAME
        try:
            result = backends.parse_valid(backends.hosted_generate(system, user), valid)
        except Exception as e:  # noqa: BLE001
            log.error("hosted model error: %s", e)
    if result is None:
        STATS["failures"] += 1
        raise HTTPException(502, "no valid score from either model")
    return {"dimension": req.dimension, "score": result.score, "confidence": result.confidence,
            "evidence_ids": result.evidence_ids, "features": {}, "reason": result.reason,
            "rubric_version": ver, "model": model, "latency_ms": round((time.time() - t0) * 1000)}
