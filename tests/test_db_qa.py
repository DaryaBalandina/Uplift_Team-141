import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, make_url, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db.models import Prediction
from app.db.session import get_db
from app.main import app

# фикстура с временной SQLite-базой и логин — из тестов авторизации
from test_auth import client, register_and_login  # noqa: F401
from test_history import FEATURES


def forward(client: TestClient, client_id: str | None) -> int:
    response = client.post("/forward", json={**FEATURES, "client_id": client_id})
    assert response.status_code == 200
    return response.json()["id"]


def history_ids(client: TestClient, **params: object) -> list[int]:
    response = client.get("/history", params=params)
    assert response.status_code == 200
    return [row["id"] for row in response.json()]


def test_forward_writes_row_equal_to_response(client: TestClient) -> None:
    body = client.post("/forward", json={**FEATURES, "client_id": None}).json()

    with app.state.test_session_local() as db:
        row = db.get(Prediction, body["id"])
    assert row is not None
    assert row.client_id is None  # client_id необязателен и хранится как NULL
    assert row.created_at is not None  # server_default now()
    assert (row.uplift, row.recommend_treatment, row.model_version) == (
        body["uplift"],
        body["recommend_treatment"],
        body["model_version"],
    )
    assert body["recommend_treatment"] is (body["uplift"] > 0)


@pytest.mark.parametrize(
    "params", [{"offset": -1}, {"offset": 2**63}, {"limit": 101}, {"limit": "abc"}]
)
def test_history_rejects_bad_query_params(client: TestClient, params: dict) -> None:
    # offset >= 2**63 раньше давал 500
    assert client.get("/history", params=params).status_code == 422


def test_forward_rejects_client_id_longer_than_column(client: TestClient) -> None:
    # колонка String(64): на Postgres длинная строка давала 500
    response = client.post("/forward", json={**FEATURES, "client_id": "x" * 65})
    assert response.status_code == 422


def test_delete_history_with_invalid_token_keeps_rows(client: TestClient) -> None:
    prediction_id = forward(client, "a")

    response = client.delete("/history", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401
    assert history_ids(client) == [prediction_id]


# --- PostgreSQL -------------------------------------------------------------
# Остальные тесты идут на SQLite через create_all и не проверяют ни миграции,
# ни ограничения настоящей СУБД. Этот тест создаёт отдельную временную базу
# на сервере из TEST_DATABASE_URL, гоняет на ней миграции и сценарий API и
# удаляет её. Пример:
#   TEST_DATABASE_URL=postgresql+psycopg://uplift:<password>@localhost:5432/postgres
PG_URL = os.getenv("TEST_DATABASE_URL")
MIGRATIONS = Path(__file__).resolve().parents[1] / "app" / "db" / "migrations"


@pytest.mark.skipif(not PG_URL, reason="TEST_DATABASE_URL не задан")
def test_postgres_migrations_match_models_and_serve_api(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = create_engine(PG_URL, isolation_level="AUTOCOMMIT")
    try:
        server.connect().close()
    except OperationalError as exc:
        pytest.skip(f"PostgreSQL недоступен: {exc.orig}")

    name = f"qa_{uuid.uuid4().hex[:12]}"
    url = make_url(PG_URL).set(database=name).render_as_string(hide_password=False)
    with server.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(url)
    try:
        monkeypatch.setattr(settings, "database_url", url)  # его читает env.py
        alembic_cfg = Config()  # без alembic.ini, чтобы не трогать логирование
        alembic_cfg.set_main_option("script_location", str(MIGRATIONS))

        command.upgrade(alembic_cfg, "head")
        command.check(alembic_cfg)  # миграции = модели, иначе исключение

        session_local = sessionmaker(bind=engine, expire_on_commit=False)

        def override_get_db():
            with session_local() as db:
                yield db

        app.dependency_overrides[get_db] = override_get_db  # фикстура уберёт
        prediction_id = forward(client, "a")
        assert history_ids(client, client_id="a") == [prediction_id]
        with session_local() as db:
            created_at = db.scalar(select(Prediction.created_at))
        assert created_at.tzinfo is not None  # timestamptz

        token = register_and_login(client, "alice")
        headers = {"Authorization": f"Bearer {token}"}
        assert client.delete("/history", headers=headers).status_code == 200
        assert history_ids(client) == []

        command.downgrade(alembic_cfg, "base")
        assert inspect(engine).get_table_names() == ["alembic_version"]
        command.upgrade(alembic_cfg, "head")  # повторный накат после отката
    finally:
        engine.dispose()
        with server.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        server.dispose()
