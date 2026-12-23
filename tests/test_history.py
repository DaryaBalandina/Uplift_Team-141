from fastapi.testclient import TestClient

# фикстура с временной SQLite-базой и логин — из тестов авторизации
from test_auth import client, register_and_login  # noqa: F401

FEATURES = {
    "client_id": "000012768d",
    "age": 45,
    "gender": "U",
    "issue_days": 590,
    "redeem_days": 120,
    "no_redeem": 0,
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
    assert deleted.status_code == 200
    assert client.get("/history").json() == []


def test_invalid_input_returns_422(client: TestClient) -> None:
    assert client.post("/forward", json={"client_id": "x"}).status_code == 422
    assert client.get("/history", params={"limit": 0}).status_code == 422


def test_reference_predictions(client: TestClient) -> None:
    # Контрольные значения исходного API для того же артефакта.
    for changes, expected in [
        ({}, -0.02586000252701487),
        ({"age": None, "redeem_days": None, "no_redeem": 1}, -0.03761739648227186),
        ({"age": 45, "redeem_days": 285, "no_redeem": 1}, -0.03761739648227186),
    ]:
        body = client.post("/forward", json={**FEATURES, **changes}).json()
        assert abs(body["uplift"] - expected) < 1e-10
        assert body["model_version"] == client.get("/info").json()["model_version"]
        assert body["recommend_treatment"] is False


def test_missing_model(client: TestClient, monkeypatch, tmp_path) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "model_path", str(tmp_path / "missing.joblib"))
    assert client.get("/health").status_code == 503
    assert client.post("/forward", json=FEATURES).status_code == 503
    assert client.get("/history").json() == []


def test_invalid_features(client: TestClient) -> None:
    for patch in [{"no_redeem": 2}, {"extra": 0}, {"gender": ""}]:
        assert client.post("/forward", json={**FEATURES, **patch}).status_code == 422


def test_non_finite_prediction_is_not_saved(client: TestClient, monkeypatch) -> None:
    from app import model
    from app.config import settings

    estimator, _, _ = model.load_model(settings.model_path)
    monkeypatch.setattr(estimator, "predict", lambda frame: [float("nan")])
    assert client.post("/forward", json=FEATURES).status_code == 503
    assert client.get("/history").json() == []


def test_client_id_is_metadata(client: TestClient) -> None:
    first = client.post("/forward", json=FEATURES).json()
    second = client.post("/forward", json={**FEATURES, "client_id": "other"}).json()
    assert first["uplift"] == second["uplift"]
    assert client.get("/history", params={"offset": 1, "limit": 1}).json() == [first]
    assert client.get("/history", params={"client_id": "other"}).json() == [second]


def test_delete_single_prediction_requires_auth_and_returns_404_for_missing_id(
    client: TestClient,
) -> None:
    first = client.post("/forward", json=FEATURES).json()
    second = client.post("/forward", json={**FEATURES, "client_id": "other"}).json()
    first_id = first["id"]
    second_id = second["id"]

    unauthorized = client.delete(f"/history/{first_id}")
    assert unauthorized.status_code == 401
    assert {
        row["id"] for row in client.get("/history").json()
    } == {first_id, second_id}

    token = register_and_login(client, "alice")
    headers = {"Authorization": f"Bearer {token}"}
    deleted = client.delete(f"/history/{first_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json() == {
        "status": "success delete experiment",
        "id": first_id,
        "deleted_by": "alice",
    }
    assert [row["id"] for row in client.get("/history").json()] == [second_id]

    missing = client.delete("/history/999999", headers=headers)
    assert missing.status_code == 404
    assert [row["id"] for row in client.get("/history").json()] == [second_id]
