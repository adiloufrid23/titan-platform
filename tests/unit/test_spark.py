from datetime import datetime

import pytest

pytest.importorskip("pyspark")
from fraud_streaming import suspicious_windows
from pyspark.sql import SparkSession
from reconciliation import CLEARING, LEDGER, PAYMENTS, reconcile


@pytest.fixture(scope="module")
def spark():
    session = (SparkSession.builder.master("local[2]").config("spark.sql.shuffle.partitions", 2)
               .config("spark.ui.enabled", False).config("spark.driver.bindAddress", "127.0.0.1").getOrCreate())
    yield session
    session.stop()


def test_every_kind_of_gap_is_found(spark):
    ids = ("ok", "no-ledger", "bad-ledger", "no-clearing", "dup-clearing", "bad-clearing")
    payments = spark.createDataFrame([(i, "A", "B", 100, "SETTLED") for i in ids]
                                     + [("rejected", "A", "B", 100, "REJECTED")], PAYMENTS)
    amounts = {i: 100 for i in ids if i != "no-ledger"} | {"bad-ledger": 90, "rejected": 100}
    ledger = spark.createDataFrame([(i, d, a) for i, a in amounts.items() for d in "DC"], LEDGER)
    clearing = spark.createDataFrame(
        [("ok", 100), ("no-ledger", 100), ("bad-ledger", 100), ("dup-clearing", 100), ("dup-clearing", 100),
         ("bad-clearing", 101), ("intrus", 5)], CLEARING)
    found = {(r.payment_id, r.anomaly) for r in reconcile(payments, ledger, clearing).collect()}
    assert found == {("no-ledger", "MISSING_LEDGER"), ("bad-ledger", "LEDGER_AMOUNT"),
                     ("rejected", "LEDGER_ON_REJECTED"), ("no-clearing", "MISSING_CLEARING"),
                     ("dup-clearing", "DUPLICATE_CLEARING"), ("bad-clearing", "CLEARING_AMOUNT"),
                     ("intrus", "UNKNOWN_CLEARING")}


def test_near_limit_pattern(spark):
    rows = [("fraude", 95_000_00, datetime(2026, 1, 1, 12, m)) for m in (1, 2, 3)]
    rows += [("normal", 50_00, datetime(2026, 1, 1, 12, m)) for m in range(5)]
    rows += [("lent", 95_000_00, datetime(2026, 1, 1, h)) for h in (1, 5, 9)]
    events = spark.createDataFrame(rows, "debtor_iban string, amount_cents bigint, event_time timestamp")
    assert {r.debtor_iban for r in suspicious_windows(events).collect()} == {"fraude"}
