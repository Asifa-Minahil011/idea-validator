import json

import pytest
from fastapi.testclient import TestClient

from src.config import ConfigError
from src.export_schema import SCHEMA_PATH, render
from src.main import create_app

from .conftest import DIMS, make_request


@pytest.fixture(scope="module")
def client(cfg):
    return TestClient(create_app(cfg))


def test_health_and_ready(client):
    assert client.get("/health").json() == {"status": "alive"}
    r = client.get("/ready").json()
    assert r["status"] == "ready" and r["config_version"]


def test_verdict_response_structure(client):
    r = client.post("/verdict", json=make_request(run_id="run_90", version=2))
    assert r.status_code == 200
    b = r.json()
    assert b["verdict"] == "GO" and b["weighted_score"] == 70.5 and b["stability"] == "BORDERLINE"
    assert b["run_id"] == "run_90" and b["version"] == 2 and b["idea_id"] == "idea_5"
    assert [s["dimension"] for s in b["scores"]] == DIMS and len(b["scores"]) == 6
    assert [g["gate"] for g in b["gates"]] == ["evidence", "feasibility", "risk", "duplicate"]
    assert b["gate_summary"] == dict.fromkeys(
        ["evidence", "feasibility", "risk", "duplicate"], "pass"
    )
    assert b["confidence"]["value"] == 0.86 and b["confidence"]["factors"]["n_sources"] == 5
    assert b["sensitivity"]["runs"] == 14 and b["sensitivity"]["flipped"] == 4
    assert b["weights"]["feasibility"] == 25 and b["weights_source"] == "preset:portfolio"
    assert b["thresholds"] == {"T_go": 70, "T_no": 50}
    assert b["config_version"] and b["engine_version"] == "m11@v1"
    assert b["reasons"] and b["explanation"]
    ids = {e["evidence_id"] for e in b["evidence_references"]}
    assert {"card_a#c0", "card_competition#c0"} <= ids
    assert b["what_would_make_go"] is None


def test_verdict_with_suggestions(client):
    b = client.post("/verdict", json=make_request(include_suggestions=True)).json()
    assert b["what_would_make_go"]["options"][0]["new_verdict"] == "GO"


def test_verdict_is_repeatable(client):
    a = client.post("/verdict", json=make_request()).text
    assert a == client.post("/verdict", json=make_request()).text


@pytest.mark.parametrize(
    "mutate",
    [
        lambda b: b["scores"]["risk"].update(score=6),
        lambda b: b["scores"]["risk"].update(score="high"),
        lambda b: b["scores"].update(bogus={"score": 1, "confidence": 1}),
        lambda b: b.update(weights={d: 10 for d in DIMS}),
        lambda b: b.pop("scores"),
        lambda b: b["evidence"].update(n_sources=-1),
    ],
)
def test_validation_errors_are_422(client, mutate):
    body = make_request()
    mutate(body)
    r = client.post("/verdict", json=body)
    assert r.status_code == 422 and r.json()["detail"]


def test_goal_errors_are_422_with_message(client):
    body = make_request()
    body["goal"] = "hobby"
    r = client.post("/verdict", json=body)
    assert r.status_code == 422 and r.json()["error"] == "invalid_input"
    assert "unknown goal" in r.json()["message"]
    body.pop("goal")
    assert "goal" in client.post("/verdict", json=body).json()["message"]


def test_insufficient_evidence_over_api(client):
    body = make_request(evidence={"n_sources": 1, "n_platforms": 1, "evidence_ids": ["a"]})
    b = client.post("/verdict", json=body).json()
    assert b["verdict"] == "INSUFFICIENT_EVIDENCE" and b["decisive_gate"] == "evidence"


def test_whatif_response_structure(client):
    r = client.post(
        "/whatif",
        json={"verdict_input": make_request(), "changes": {"competition": {"score": 3.0}}},
    )
    assert r.status_code == 200
    b = r.json()
    assert b["original_verdict"] == "GO" and b["original_weighted_score"] == 70.5
    assert b["modified_weighted_score"] == 73.5 and b["new_verdict"] == "GO"
    assert len(b["modified_scores"]) == 6 and len(b["modified_gates"]) == 4
    assert b["changes_applied"][0]["dimension"] == "competition" and b["explanation"]


def test_whatif_errors(client):
    r = client.post(
        "/whatif", json={"verdict_input": make_request(), "changes": {"nope": {"score": 3}}}
    )
    assert r.status_code == 422
    body = make_request(
        scores={**dict(zip(DIMS, [3, 2, 3, 4, 3.5, 4.5], strict=True)), "risk": None}
    )
    r = client.post("/whatif", json={"verdict_input": body, "changes": {"risk": {"score": 3}}})
    assert r.status_code == 422 and "confidence" in r.json()["message"]


def test_bad_config_fails_at_startup(tmp_path, monkeypatch):
    p = tmp_path / "v.yaml"
    p.write_text("config_version: x\n")
    monkeypatch.setenv("VERDICT_CONFIG", str(p))
    with pytest.raises(ConfigError):
        create_app()


def test_committed_schema_is_up_to_date():
    assert json.loads(SCHEMA_PATH.read_text()) == json.loads(
        render()
    ), "run: python -m src.export_schema"
