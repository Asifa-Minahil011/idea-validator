import json

import pytest
from fastapi.testclient import TestClient

from src import backends, main

GOOD = json.dumps({"score": 3, "confidence": 0.7, "evidence_ids": ["c1#c0"], "reason": "ok"})
REQ = {"dimension": "competition", "idea_name": "x", "idea_text": "y",
       "evidence": [{"evidence_id": "c1#c0", "name": "n", "source": "devto", "quote": "q"}]}


@pytest.fixture(autouse=True)
def rubrics(monkeypatch, tmp_path):
    from src import prompt
    (tmp_path / "competition.yaml").write_text("version: 1\nanchors: {0: a, 5: b}\n")
    monkeypatch.setattr(prompt, "RUBRIC_DIR", tmp_path)
    for k in main.STATS:
        main.STATS[k] = 0


def post():
    return TestClient(main.app).post("/score", json=REQ)


def test_valid_local_reply(monkeypatch):
    monkeypatch.setattr(backends, "local_generate", lambda s, u: GOOD)
    r = post()
    assert r.status_code == 200 and r.json()["model"] == main.MODEL_NAME


def test_invalid_json_retries_then_falls_back(monkeypatch):
    monkeypatch.setattr(backends, "local_generate", lambda s, u: "not json")
    monkeypatch.setattr(backends, "hosted_generate", lambda s, u: GOOD)
    r = post()
    assert r.json()["model"] == main.HOSTED_NAME
    assert main.STATS["retries"] == 1 and main.STATS["fallbacks"] == 1


def test_fake_evidence_id_is_rejected(monkeypatch):
    bad = json.dumps({"score": 3, "confidence": 0.7, "evidence_ids": ["made#up"], "reason": "x"})
    monkeypatch.setattr(backends, "local_generate", lambda s, u: bad)
    monkeypatch.setattr(backends, "hosted_generate", lambda s, u: GOOD)
    assert post().json()["model"] == main.HOSTED_NAME


def test_both_models_fail_gives_502(monkeypatch):
    monkeypatch.setattr(backends, "local_generate", lambda s, u: "x")
    monkeypatch.setattr(backends, "hosted_generate", lambda s, u: (_ for _ in ()).throw(RuntimeError("down")))
    assert post().status_code == 502


def test_out_of_range_score_is_rejected():
    assert backends.parse_valid('{"score": 9, "confidence": 0.5, "evidence_ids": [], "reason": "x"}', set()) is None


def test_no_citation_when_evidence_exists_is_rejected():
    assert backends.parse_valid('{"score": 2, "confidence": 0.5, "evidence_ids": [], "reason": "x"}', {"c1#c0"}) is None
