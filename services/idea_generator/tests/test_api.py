import json
import pathlib

import pytest
from fastapi.testclient import TestClient
from src import main
from src.debate import DebateOrchestrator

from .helpers import Boom, ScriptedGapAnalyst, ScriptedSkeptic

client = TestClient(main.app)
EXAMPLE = json.loads((pathlib.Path(__file__).parent.parent / "examples" / "request.json").read_text())


def test_health_and_ready():
    assert client.get("/health").json() == {"status": "alive"}
    r = client.get("/ready")
    assert r.status_code == 200 and r.json()["agent_mode"] == "mock"


def test_generate_example_request():
    r = client.post("/generate", json=EXAMPLE)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["mock_agents"] is True and body["run_id"] == "demo_run_1"
    assert body["max_rounds"] == 3 and body["rounds_run"] <= 3
    known = {e["evidence_id"] for e in EXAMPLE["research"]["evidence"]}
    for s in body["survivors"]:
        assert {e["evidence_id"] for e in s["evidence"]} <= known
        assert s["hours"]["fits"]


@pytest.mark.parametrize("patch", [
    {"max_rounds": 4}, {"max_rounds": 0}, {"max_ideas": 0}, {"max_ideas": 11},
    {"profile": {"hours_per_week": 0, "weeks_available": 4, "goal": "portfolio"}},
    {"profile": {"hours_per_week": 5, "weeks_available": 4, "goal": "unknown"}},
    {"unexpected": 1}, {"profile": None},
])
def test_invalid_input_is_422(patch):
    r = client.post("/generate", json={**EXAMPLE, **patch})
    assert r.status_code == 422


def test_empty_body_is_422():
    assert client.post("/generate", json={}).status_code == 422


def test_empty_research_returns_200_with_empty_result():
    body = client.post("/generate", json={**EXAMPLE, "research": {}}).json()
    assert body["status"] == "empty" and body["termination_reason"] == "no_research"


def test_agent_failure_is_502(monkeypatch):
    monkeypatch.setattr(main, "get_orchestrator", lambda: DebateOrchestrator(Boom(), ScriptedGapAnalyst(), ScriptedSkeptic()))
    assert client.post("/generate", json=EXAMPLE).status_code == 502


def test_unavailable_agent_mode_is_503(monkeypatch):
    monkeypatch.setattr(main, "AGENT_MODE", "llm")
    assert client.get("/ready").status_code == 503
    assert client.post("/generate", json=EXAMPLE).status_code == 503
