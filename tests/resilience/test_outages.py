"""Tests de panne : on arrête un composant pendant le trafic et on vérifie qu'aucun paiement n'est perdu.

    make resilience     (environ une minute ; arrête et redémarre des conteneurs du projet titan)"""

import json
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "e2e"))
from test_platform import ALPHA, BETA, DELTA, ROOT, call, payment, sql, wait_final  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def quiet_minute():
    """La règle de vélocité regarde la dernière minute : un test de charge récent fausserait les résultats."""
    for _ in range(70):
        if int(sql("SELECT count(*) FROM titan.payments WHERE created_at > now() - INTERVAL '1 minute'")) < 5:
            return
        time.sleep(1)


def compose(*args, stdin=None):
    return subprocess.run(["docker", "compose", "--project-directory", str(ROOT), *args], input=stdin,
                          capture_output=True, text=True, check=True, cwd=ROOT).stdout


@pytest.fixture
def outage():
    stopped = []

    def stop(service):
        stopped.append(service)
        compose("stop", "-t", "5", service)

    yield stop
    for service in stopped:
        compose("start", service)


def test_kafka_outage_loses_nothing(outage):
    outage("kafka")
    accepted = [call("POST", "/v1/payments", payment(DELTA, BETA, 7)) for _ in range(10)]
    assert {status for status, *_ in accepted} == {202}  # l'outbox absorbe la panne
    assert int(sql("SELECT outbox_backlog FROM titan.v_payment_health")) >= 10
    compose("start", "kafka")
    assert {wait_final(body["id"], 60)["status"] for _, body, _ in accepted} == {"SETTLED"}


def test_database_outage_is_reported_then_recovers(outage):
    outage("postgres")
    key = str(uuid4())
    status, _, headers = call("POST", "/v1/payments", payment(DELTA, ALPHA, 9), key)
    assert status == 503 and headers["retry-after"] == "5"
    assert call("GET", "/health/live")[0] == 200  # le pod reste vivant : le redémarrer n'aiderait pas
    compose("start", "postgres")
    for _ in range(30):
        # Le client réessaie avec la même clé : un seul paiement au final.
        status, body, _ = call("POST", "/v1/payments", payment(DELTA, ALPHA, 9), key)
        if status in (200, 202):
            break
        time.sleep(1)
    assert wait_final(body["id"], 60)["status"] == "SETTLED"
    assert sql(f"SELECT count(*) FROM titan.payments WHERE idempotency_key = '{key}'") == "1"


def test_processor_crash_does_not_double_settle():
    before = [call("POST", "/v1/payments", payment(BETA, DELTA, 3))[1]["id"] for _ in range(10)]
    compose("kill", "payment-processor")  # SIGKILL : aucun arrêt propre
    after = [call("POST", "/v1/payments", payment(BETA, DELTA, 3))[1]["id"] for _ in range(5)]
    compose("start", "payment-processor")
    results = [wait_final(i, 90) for i in before + after]
    assert {r["status"] for r in results} <= {"SETTLED", "REJECTED"}
    ids = ",".join(f"'{i}'" for i in before + after)
    assert sql(f"SELECT coalesce(max(n), 0) FROM (SELECT count(*) n FROM titan.ledger_entries "
               f"WHERE payment_id IN ({ids}) GROUP BY payment_id, direction) x") in ("0", "1")
    assert sql("SELECT count(*) FROM titan.v_ledger_imbalance") == "0"


def test_poison_message_goes_to_dlq_and_can_be_replayed():
    body = call("POST", "/v1/payments", payment(ALPHA, DELTA, 5))[1]
    wait_final(body["id"])
    compose("exec", "-T", "kafka", "/opt/kafka/bin/kafka-console-producer.sh", "--bootstrap-server", "localhost:9092",
            "--topic", "payments.requested", stdin="ceci n'est pas du JSON\n")
    # Le consommateur n'est pas bloqué par le message empoisonné.
    assert wait_final(call("POST", "/v1/payments", payment(ALPHA, DELTA, 6))[1]["id"])["status"] in ("SETTLED", "REJECTED")
    for _ in range(20):
        out = compose("exec", "-T", "payment-processor", "python", "-m", "processor.replay_dlq")
        if "à rejouer (simulation)" in out and not out.startswith("0 "):
            break
        time.sleep(1)
    assert "Expecting value" in out, json.dumps(out)
