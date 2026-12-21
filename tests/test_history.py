from fastapi.testclient import TestClient

# фикстура с временной SQLite-базой и логин — из тестов авторизации
from test_auth import client, register_and_login  # noqa: F401

FEATURES = {
    "client_id": "000012768d",
    "age": 45,
    "gender": "U",
    "issue_days": 590,
    "recency_days": 4.0,
    "n_receipts": 4,
    "purchase_sum": 2803.0,
    "avg_receipt": 700.75,
    "regular_points_received": 25.7,
    "express_points_received": 0.0,
    "regular_points_spent": 0.0,
    "express_points_spent": 0.0,
    "activity_share_30d": 0.5,
}


def test_forward_is_saved_to_history_and_deleted_with_jwt(client: TestClient) -> None:
    predicted = client.post("/forward", json=FEATURES)
    assert predicted.status_code == 200

    history = client.get("/history", params={"client_id": "000012768d"}).json()
    assert [row["id"] for row in history] == [predicted.json()["id"]]

    assert client.delete("/history").status_code == 401
    token = register_and_login(client, "alice")
    deleted = client.delete("/history", headers={"Authorization": f"Bearer {token}"})
    assert deleted.status_code == 204
    assert client.get("/history").json() == []


def test_invalid_input_returns_422(client: TestClient) -> None:
    assert client.post("/forward", json={"client_id": "x"}).status_code == 422
    assert client.get("/history", params={"limit": 0}).status_code == 422
