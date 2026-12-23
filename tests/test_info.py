from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_info() -> None:
    response = client.get("/info")
    assert response.status_code == 200
    assert set(response.json()) == {"name", "description", "model", "model_version"}


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
