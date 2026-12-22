from datetime import UTC, datetime
from uuid import uuid4

import pytest
from app.main import create_app
from app.models import PaymentRequest
from app.repository import IdempotencyConflict, UnknownAccount
from fastapi.testclient import TestClient
from psycopg import OperationalError
from pydantic import ValidationError

GOOD = {"debtor_iban": "FR7630001007941234567890185", "creditor_iban": "DE89370400440532013000", "amount_cents": 1500}
HEADERS = {"x-api-key": "secret-de-test", "idempotency-key": "cle-0001"}


class FakeRepo:
    def __init__(self):
        self.rows, self.error = {}, None

    def create(self, req, key, cid):
        if self.error:
            raise self.error
        if key in self.rows:
            return self.rows[key], False
        self.rows[key] = {**req.model_dump(), "id": uuid4(), "status": "PENDING", "reject_reason": None,
                          "correlation_id": cid, "created_at": datetime.now(UTC), "settled_at": None}
        return self.rows[key], True

    def get(self, payment_id):
        return next((r for r in self.rows.values() if r["id"] == payment_id), None)

    def health(self):
        if self.error:
            raise self.error
        return {"pending": 1, "stuck": 0, "outbox_backlog": 0}


@pytest.fixture
def repo():
    return FakeRepo()


@pytest.fixture
def client(repo):
    with TestClient(create_app(repo, "secret-de-test")) as c:
        yield c


def test_create_then_replay(client):
    first = client.post("/v1/payments", json=GOOD, headers=HEADERS)
    again = client.post("/v1/payments", json=GOOD, headers=HEADERS)
    assert (first.status_code, again.status_code) == (202, 200)
    assert first.json()["id"] == again.json()["id"]
    assert again.headers["idempotent-replay"] == "true"
    assert client.get(f"/v1/payments/{first.json()['id']}", headers=HEADERS).status_code == 200


@pytest.mark.parametrize(("error", "status"), [
    (IdempotencyConflict(), 409), (UnknownAccount(), 422), (OperationalError("panne"), 503)])
def test_errors_are_mapped(client, repo, error, status):
    repo.error = error
    assert client.post("/v1/payments", json=GOOD, headers=HEADERS).status_code == status


def test_metrics_survive_a_database_outage(client, repo):
    repo.error = OperationalError("panne")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "titan_payments_pending NaN" in response.text


@pytest.mark.parametrize("headers", [{}, {"x-api-key": "faux", "idempotency-key": "cle-0001"},
                                     {"x-api-key": "secret-de-test"}])
def test_missing_or_bad_headers(client, headers):
    assert client.post("/v1/payments", json=GOOD, headers=headers).status_code in (401, 422)


def test_hostile_correlation_id_is_replaced(client):
    response = client.get("/health/live", headers={"x-correlation-id": 'x","level":"FAUX'})
    assert "FAUX" not in response.headers["x-correlation-id"]


@pytest.mark.parametrize("change", [
    {"debtor_iban": "FR7630001007941234567890186"}, {"debtor_iban": GOOD["creditor_iban"]},
    {"amount_cents": 0}, {"amount_cents": 10.5}, {"amount_cents": "100"}, {"currency": "USD"}, {"inconnu": 1}])
def test_model_refuses(change):
    with pytest.raises(ValidationError):
        PaymentRequest(**{**GOOD, **change})


def test_iban_is_normalised():
    assert PaymentRequest(**{**GOOD, "debtor_iban": "fr76 3000 1007 9412 3456 7890 185"}).debtor_iban == GOOD["debtor_iban"]
