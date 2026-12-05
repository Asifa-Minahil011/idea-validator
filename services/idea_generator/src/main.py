"""M8 Idea Generator API. Stateless: nothing is stored; M3 owns persistence."""
import os

from fastapi import FastAPI, HTTPException

from .agents import build_mock_agents
from .debate import AgentFailure, DebateOrchestrator
from .models import GenerationRequest, GenerationResult

app = FastAPI(title="M8 Idea Generator")
AGENT_MODE = os.environ.get("M8_AGENT_MODE", "mock")


def get_orchestrator() -> DebateOrchestrator:
    if AGENT_MODE == "mock":
        return DebateOrchestrator(*build_mock_agents())
    # LLM-backed agents are not implemented yet; implement the protocols in src/agents/base.py
    raise HTTPException(503, f"agent mode '{AGENT_MODE}' is not available (only 'mock' exists)")


@app.get("/health")
def health():
    return {"status": "alive"}


@app.get("/ready")
def ready():
    get_orchestrator()  # raises 503 if the configured agents cannot be built
    return {"status": "ready", "agent_mode": AGENT_MODE}


@app.post("/generate", response_model=GenerationResult)
def generate(req: GenerationRequest) -> GenerationResult:
    orch = get_orchestrator()
    try:
        return orch.run(req)
    except AgentFailure as exc:
        raise HTTPException(502, str(exc))
