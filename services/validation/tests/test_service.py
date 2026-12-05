import pytest
from fastapi.testclient import TestClient

from src.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"status": "alive"}


def test_ready_reports_rubric_version():
    r = client.get("/ready")
    assert r.status_code == 200 and r.json()["rubric_version"] == "2.0"


def test_ready_is_503_when_rubrics_missing(monkeypatch, tmp_path):
    monkeypatch.setenv("VALIDATION_RUBRICS", str(tmp_path / "nope.json"))
    r = client.get("/ready")
    assert r.status_code == 503 and "rubrics unavailable" in r.json()["detail"]


def test_ready_is_503_when_rubrics_invalid(monkeypatch, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"version": "x"}')
    monkeypatch.setenv("VALIDATION_RUBRICS", str(bad))
    assert client.get("/ready").status_code == 503


def test_rubric_path_env_override_is_used(monkeypatch):
    from src.rubrics import DEFAULT_RUBRIC_PATH, default_rubric_path, load_rubrics

    assert default_rubric_path() == DEFAULT_RUBRIC_PATH
    monkeypatch.setenv("VALIDATION_RUBRICS", str(DEFAULT_RUBRIC_PATH))
    assert load_rubrics()["version"] == "2.0"
    monkeypatch.setenv("VALIDATION_RUBRICS", "/nonexistent.json")
    with pytest.raises(OSError):
        load_rubrics()
