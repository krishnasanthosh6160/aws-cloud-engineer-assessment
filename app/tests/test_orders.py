import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import Settings
from app.main import create_app
from app.models import Base

KEY = "test-key-only-not-a-real-secret-123"
BODY = {"customer_id": "customer-1", "currency": "USD", "items": [{"sku": "BOOK", "quantity": 2, "unit_price_cents": 1250}]}


@pytest.fixture
def api(tmp_path):
    application = create_app(Settings(f"sqlite:///{tmp_path / 'test.db'}", KEY))
    Base.metadata.create_all(application.state.engine)
    with TestClient(application) as client:
        yield client


def headers(key="order-key-001"):
    return {"X-API-Key": KEY, "Idempotency-Key": key}


def test_create_get_and_replay(api):
    first = api.post("/orders", json=BODY, headers=headers())
    assert first.status_code == 201
    assert first.json()["total_cents"] == 2500
    second = api.post("/orders", json=BODY, headers=headers())
    assert second.status_code == 201
    assert second.json() == first.json()
    assert second.headers["Idempotency-Replayed"] == "true"
    assert api.get(first.headers["Location"], headers=headers()).json() == first.json()


def test_conflicting_key(api):
    api.post("/orders", json=BODY, headers=headers())
    assert api.post("/orders", json={**BODY, "currency": "EUR"}, headers=headers()).status_code == 409


@pytest.mark.parametrize("payload", [{}, {**BODY, "items": []}, {**BODY, "currency": "usd"},
    {**BODY, "items": [{"sku": "X", "quantity": 0, "unit_price_cents": 1}]},
    {**BODY, "items": [{"sku": "X", "quantity": 1, "unit_price_cents": 1.5}]}])
def test_validation(api, payload):
    assert api.post("/orders", json=payload, headers=headers()).status_code == 422


def test_auth_and_missing_key(api):
    assert api.post("/orders", json=BODY).status_code == 401
    assert api.post("/orders", json=BODY, headers={"X-API-Key": KEY}).status_code == 422


def test_missing_and_invalid_id(api):
    assert api.get(f"/orders/{uuid4()}", headers=headers()).status_code == 404
    assert api.get("/orders/nope", headers=headers()).status_code == 422


def test_database_failure_keeps_liveness(api):
    Base.metadata.drop_all(api.app.state.engine)
    assert api.get("/health").status_code == 200
    assert api.get("/ready").status_code == 503
    response = api.post("/orders", json=BODY, headers=headers())
    assert response.status_code == 503
    assert "INSERT" not in response.text


@pytest.mark.postgres
def test_postgres_concurrent_retries():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("PostgreSQL integration database not configured")
    application = create_app(Settings(url, KEY))
    # CI runs Alembic first; this test deliberately does not create the schema.
    key = str(uuid4())
    with TestClient(application) as client:
        with ThreadPoolExecutor(max_workers=8) as pool:
            responses = list(pool.map(lambda _: client.post("/orders", json=BODY, headers=headers(key)), range(16)))
        assert {r.status_code for r in responses} == {201}
        assert len({r.json()["id"] for r in responses}) == 1
        with application.state.engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM orders WHERE idempotency_key=:key"), {"key": key}).scalar() == 1
