"""Tests de bout en bout contre la plateforme démarrée (make up && make e2e)."""

import json
import os
import socket
import ssl
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services/tcp-gateway"))
from gateway.protocol import encode_payment, frame  # noqa: E402

ENV = dict(line.split("=", 1) for line in (ROOT / ".env").read_text().splitlines()
           if "=" in line and not line.startswith("#"))
ALPHA, BETA = "FR7630001007941234567890185", "FR7630004000031234567890143"
DELTA, EPSILON, ZETA = "DE89370400440532013000", "ES9121000418450200051332", "IT60X0542811101000000123456"
TLS = ssl.create_default_context(cafile=ROOT / "deploy/apache/certs/server.crt")
# Accès direct : un éventuel proxy d'entreprise ne doit pas intercepter localhost.
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=TLS))


def call(method, path, body=None, key=None, api_key=None, headers=None):
    request = urllib.request.Request(
        "https://localhost:8443" + path, json.dumps(body).encode() if body else None, method=method,
        headers={"content-type": "application/json", "x-api-key": api_key or ENV["API_KEY"],
                 "idempotency-key": key or str(uuid4()), **(headers or {})})
    try:
        with OPENER.open(request, timeout=15) as response:
            return response.status, json.load(response), response.headers
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers


def payment(debtor=ALPHA, creditor=BETA, amount=100):
    return {"debtor_iban": debtor, "creditor_iban": creditor, "amount_cents": amount}


def wait_final(payment_id, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        body = call("GET", f"/v1/payments/{payment_id}")[1]
        if body["status"] != "PENDING":
            return body
        time.sleep(0.2)
    pytest.fail(f"{payment_id} toujours en attente après {timeout} s")


def sql(query):
    out = subprocess.run(["docker", "compose", "--project-directory", str(ROOT), "exec", "-T", "postgres",
                          "psql", "-U", "titan_owner", "-d", "titan", "-qAtc", query],
                         capture_output=True, text=True, check=True, cwd=ROOT)
    return out.stdout.strip()


def test_payment_is_settled():
    status, body, headers = call("POST", "/v1/payments", payment(), headers={"x-correlation-id": "e2e-correlation-1"})
    assert status == 202
    assert headers["x-correlation-id"] == "e2e-correlation-1"
    final = wait_final(body["id"])
    assert (final["status"], final["correlation_id"]) == ("SETTLED", "e2e-correlation-1")
    assert sql("SELECT string_agg(direction, '' ORDER BY direction) FROM titan.ledger_entries "
               f"WHERE payment_id = '{body['id']}'") == "CD"


def test_replay_returns_same_payment_and_conflict_is_refused():
    key = str(uuid4())
    first = call("POST", "/v1/payments", payment(), key)
    again = call("POST", "/v1/payments", payment(), key)
    assert again[0] == 200 and again[1]["id"] == first[1]["id"]
    assert again[2]["idempotent-replay"] == "true"
    assert call("POST", "/v1/payments", payment(amount=999), key)[0] == 409


@pytest.mark.parametrize(("body", "reason"), [
    (payment(EPSILON, BETA, 9_000_00), "INSUFFICIENT_FUNDS"),
    (payment(ZETA, BETA), "DEBTOR_NOT_ACTIVE"),
    (payment(DELTA, BETA, 100_000_01), "LIMIT_EXCEEDED"),
])
def test_business_rejections(body, reason):
    assert wait_final(call("POST", "/v1/payments", body)[1]["id"])["reject_reason"] == reason


def test_invalid_inputs_and_auth():
    assert call("POST", "/v1/payments", payment(debtor="FR7630001007941234567890186"))[0] == 422
    assert call("POST", "/v1/payments", payment(amount=-5))[0] == 422
    assert call("POST", "/v1/payments", payment(), api_key="mauvaise-cle")[0] == 401


def test_internal_routes_are_not_public():
    assert call("GET", "/metrics")[0] in (403, 404)
    assert call("GET", "/health/ready")[0] in (403, 404)
    assert call("GET", "/health/live")[0] == 200


def exchange(raw):
    with socket.create_connection(("127.0.0.1", 7000), 5) as sock:
        sock.sendall(raw)
        stream = sock.makefile("rb")
        return stream.read(struct.unpack(">I", stream.read(4))[0]).decode()


def test_tcp_gateway():
    raw = encode_payment(uuid4().hex[:16].upper(), ALPHA, BETA, 4200)
    answer = exchange(raw)
    assert answer.startswith("OK|")
    assert exchange(raw) == answer  # même référence, même paiement
    final = wait_final(answer[3:])
    assert (final["status"], final["channel"], final["amount_cents"]) == ("SETTLED", "TCP", 4200)
    assert exchange(frame(b"n'importe quoi")) == "KO|FORMAT"


def test_concurrent_cross_payments_keep_the_books_balanced():
    """Virements croisés A->B et B->A simultanés : cas typique d'interblocage."""
    total = sql("SELECT sum(balance_cents) FROM titan.accounts")
    bodies = [payment(ALPHA, BETA, 10) if i % 2 else payment(BETA, ALPHA, 10) for i in range(120)]
    with ThreadPoolExecutor(20) as pool:
        ids = [r[1]["id"] for r in pool.map(lambda b: call("POST", "/v1/payments", b), bodies)]
    results = [wait_final(i, 40) for i in ids]
    # Au-delà de 20 paiements par minute, la règle de vélocité doit se déclencher.
    assert {r["reject_reason"] for r in results} <= {None, "VELOCITY_FRAUD"}
    assert any(r["reject_reason"] == "VELOCITY_FRAUD" for r in results)
    assert sql("SELECT sum(balance_cents) FROM titan.accounts") == total
    assert sql("SELECT count(*) FROM titan.v_ledger_imbalance") == "0"


def test_no_error_under_load():
    """Non-régression : interblocage entre dépôt et règlement (docs/post-mortem-001.md)."""
    done = subprocess.run([sys.executable, str(ROOT / "scripts/load.py"), "8", "16"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout


def test_ledger_cannot_be_modified():
    with pytest.raises(subprocess.CalledProcessError):
        sql("UPDATE titan.ledger_entries SET amount_cents = 1")


@pytest.mark.skipif(os.getenv("WITH_LOGS") != "1", reason="profil logs non démarré (WITH_LOGS=1)")
def test_logs_are_searchable_by_correlation_id():
    cid = f"e2e-{uuid4()}"
    wait_final(call("POST", "/v1/payments", payment(), headers={"x-correlation-id": cid})[1]["id"])
    query = {"size": 50, "query": {"term": {"correlation_id": cid}}}
    for _ in range(40):
        request = urllib.request.Request("http://127.0.0.1:9200/titan-logs-*/_search", json.dumps(query).encode(),
                                         {"content-type": "application/json"})
        try:
            with OPENER.open(request, timeout=5) as response:
                hits = json.load(response)["hits"]["hits"]
        except urllib.error.HTTPError:  # index du jour en cours de création
            hits = []
        services = {h["_source"]["service"] for h in hits}
        if {"apache", "payment-api", "payment-processor"} <= services:
            return
        time.sleep(1)
    pytest.fail(f"services trouvés : {services}")
