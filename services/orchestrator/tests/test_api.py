from fastapi.testclient import TestClient

from services.orchestrator.src.main import app


def test_health():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_validate_rejects_invalid_generation_request():
    response = TestClient(app).post("/validate", json={})
    assert response.status_code == 422
