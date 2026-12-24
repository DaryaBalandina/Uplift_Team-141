from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.db.base import Base
from app.db.models import User
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(
        settings,
        "jwt_secret_key",
        "test-secret-key-is-at-least-32-bytes-long",
    )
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

    def override_get_db():
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.state.test_session_local = test_session_local
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        if hasattr(app.state, "test_session_local"):
            del app.state.test_session_local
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


def test_registration_stores_combined_salt_and_hash_only(
    client: TestClient,
) -> None:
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
    response = client.delete(
        "/history",
        headers={"Authorization": "Bearer invalid"},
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


def test_experiment_routes_are_not_registered(client: TestClient) -> None:
    openapi_paths = client.get("/openapi.json").json()["paths"]
    assert not any(path.startswith("/experiments") for path in openapi_paths)
    assert client.get("/experiments/list_experiments").status_code == 404
