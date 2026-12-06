"""FastAPI entry point for M3 Orchestrator."""

from fastapi import FastAPI, HTTPException

from services.idea_generator.src.models import GenerationRequest

from .pipeline import run_pipeline

app = FastAPI(title="M3 Orchestrator", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "alive"}


@app.post("/validate")
async def validate(request: GenerationRequest) -> dict:
    try:
        return await run_pipeline(request)
    except RuntimeError as exc:
        message = str(exc)
        status_code = 504 if "timed out" in message else 502
        raise HTTPException(status_code=status_code, detail=message) from exc
