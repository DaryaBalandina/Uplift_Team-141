from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import User
from app.db.session import get_db
from app.config import settings
from app.experiments import clear_experiments
from app.main import app


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(settings, "jwt_secret_key", "test-secret-key-is-at-least-32-bytes-long")
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(test_engine)
    test_session_local = sessionmaker(
        bind=test_engine,
        autoflush=False,
        expire_on_commit=False,
    )
    app.state.test_session_local = test_session_local

    def override_get_db():
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    clear_experiments()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.pop(get_db, None)
    del app.state.test_session_local
    clear_experiments()
    test_engine.dispose()


def register_and_login(client: TestClient, username: str) -> str:
    registration = client.post(
        "/auth/register",
        json={"username": username, "password": "correct-password"},
    )
    assert registration.status_code == 201

    login = client.post(
        "/auth/token",
        json={"username": username, "password": "correct-password"},
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def test_register_and_issue_token(client: TestClient) -> None:
    token = register_and_login(client, "alice")
    assert token


def test_registration_stores_combined_salt_and_hash_only(client: TestClient) -> None:
    response = client.post(
        "/auth/register",
        json={"username": "alice", "password": "correct-password"},
    )
    assert response.status_code == 201

    with app.state.test_session_local() as db:
        user = db.query(User).filter_by(username="alice").one()
        assert len(user.password) == 48
        assert not hasattr(user, "password_hash")
        assert not hasattr(user, "password_salt")


def test_register_duplicate_username_returns_409(client: TestClient) -> None:
    register_and_login(client, "alice")
    response = client.post(
        "/auth/register",
        json={"username": "alice", "password": "another-password"},
    )
    assert response.status_code == 409


def test_invalid_credentials_return_401(client: TestClient) -> None:
    client.post(
        "/auth/register",
        json={"username": "alice", "password": "correct-password"},
    )
    response = client.post(
        "/auth/token",
        json={"username": "alice", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Incorrect username or password"}
    assert response.headers["www-authenticate"] == "Bearer"


def test_unknown_user_returns_same_401_message(client: TestClient) -> None:
    response = client.post(
        "/auth/token",
        json={"username": "unknown", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Incorrect username or password"}


def test_token_endpoint_documents_invalid_credentials(client: TestClient) -> None:
    operation = client.get("/openapi.json").json()["paths"]["/auth/token"]["post"]
    assert "application/json" in operation["requestBody"]["content"]
    response_401 = operation["responses"]["401"]
    assert response_401["description"] == "Incorrect username or password"
    assert response_401["content"]["application/json"]["schema"]["$ref"].endswith(
        "/ErrorResponse"
    )


def test_invalid_bearer_token_returns_401(client: TestClient) -> None:
    response = client.get(
        "/experiments/list_experiments",
        headers={"Authorization": "Bearer not-a-valid-jwt"},
    )
    assert response.status_code == 401


def test_token_issuance_requires_a_configured_secret(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client.post(
        "/auth/register",
        json={"username": "alice", "password": "correct-password"},
    )
    monkeypatch.setattr(settings, "jwt_secret_key", None)
    response = client.post(
        "/auth/token",
        json={"username": "alice", "password": "correct-password"},
    )
    assert response.status_code == 503


def test_experiment_routes_require_authentication(client: TestClient) -> None:
    payload = {
        "name": "baseline",
        "model_name": "T-learner",
        "dataset_version": "v1",
    }
    assert client.get("/experiments/list_experiments").status_code == 401
    assert client.post("/experiments/create_experiment", json=payload).status_code == 401
    assert client.delete("/experiments/nonexistent").status_code == 401


def test_authenticated_user_can_create_list_and_delete_experiment(
    client: TestClient,
) -> None:
    token = register_and_login(client, "alice")
    headers = {"Authorization": f"Bearer {token}"}
    payload = {
        "name": "baseline",
        "model_name": "T-learner",
        "dataset_version": "v1",
    }

    created = client.post(
        "/experiments/create_experiment",
        json=payload,
        headers=headers,
    )
    assert created.status_code == 201
    experiment_id = created.json()["id"]
    assert created.json()["owner"] == "alice"
    assert created.json()["status"] == "created"

    listed = client.get("/experiments/list_experiments", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [experiment_id]

    deleted = client.delete(f"/experiments/{experiment_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json() == {
        "status": "success_delete",
        "id": experiment_id,
    }
    assert client.get("/experiments/list_experiments", headers=headers).json() == []


def test_user_cannot_delete_another_users_experiment(client: TestClient) -> None:
    alice_token = register_and_login(client, "alice")
    bob_token = register_and_login(client, "bob")
    created = client.post(
        "/experiments/create_experiment",
        json={
            "name": "baseline",
            "model_name": "T-learner",
            "dataset_version": "v1",
        },
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    response = client.delete(
        f"/experiments/{created.json()['id']}",
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert response.status_code == 403


def test_invalid_experiment_payload_returns_422(client: TestClient) -> None:
    token = register_and_login(client, "alice")
    response = client.post(
        "/experiments/create_experiment",
        json={"name": "", "model_name": "T-learner", "dataset_version": "v1"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422
