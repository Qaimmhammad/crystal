from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app import main, seed_departments, setup_local, setup_server
from app.auth import password_hasher
from app.database import database_url, get_db_session
from app.models import AdminUser
from app.throttle import throttle

TEST_USERNAME = "dashboard_test"
TEST_PASSWORD = "generated-for-integration-tests-only"


@pytest.fixture
def db_engine(monkeypatch):
    if database_url.host not in {"127.0.0.1", "localhost", "::1"}:
        pytest.fail("Integration tests require local PostgreSQL")
    url = database_url.set(database="crystal_test")
    schema = f"crystal_test_{uuid4().hex}"
    base = create_engine(url, connect_args={"connect_timeout": 3})
    with base.begin() as conn:
        conn.execute(CreateSchema(schema))

    isolated = create_engine(
        url,
        connect_args={"options": f"-csearch_path={schema}", "connect_timeout": 3},
    )
    try:
        with isolated.begin() as conn:
            config = Config("alembic.ini")
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
        monkeypatch.setattr(main, "engine", isolated)
        monkeypatch.setattr(seed_departments, "engine", isolated)
        monkeypatch.setattr(setup_local, "engine", isolated)
        monkeypatch.setattr(setup_server, "engine", isolated)
        yield isolated
    finally:
        isolated.dispose()
        with base.begin() as conn:
            conn.execute(DropSchema(schema, cascade=True))
        base.dispose()


@pytest.fixture
def client(db_engine):
    def session_override():
        with Session(db_engine) as db:
            yield db

    main.app.dependency_overrides[get_db_session] = session_override
    throttle.buckets.clear()
    try:
        with TestClient(main.app) as test_client:
            yield test_client
    finally:
        main.app.dependency_overrides.pop(get_db_session, None)


@pytest.fixture
def admin_headers(client, db_engine):
    with Session(db_engine) as db, db.begin():
        db.add(AdminUser(
            username=TEST_USERNAME,
            password_hash=password_hasher.hash(TEST_PASSWORD),
        ))
    response = client.post(
        "/api/admin/login", json={"username": TEST_USERNAME, "password": TEST_PASSWORD}
    )
    assert response.status_code == 200
    return {"X-CSRF-Token": response.json()["csrf_token"]}
