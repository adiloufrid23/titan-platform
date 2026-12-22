"""Rapprochement de fin de journée : paiements internes / grand livre / fichier de compensation.

    spark-submit reconciliation.py --day 2026-01-31 --input DIR --output DIR

Entrées CSV dans DIR : payments.csv, ledger.csv, clearing.csv (produites par export_day.sh).
Code retour : 0 = tout concorde, 3 = écarts trouvés."""

import argparse
import json
import sys

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

PAYMENTS = "id string, debtor_iban string, creditor_iban string, amount_cents bigint, status string"
LEDGER = "payment_id string, direction string, amount_cents bigint"
CLEARING = "payment_id string, amount_cents bigint"


def reconcile(payments: DataFrame, ledger: DataFrame, clearing: DataFrame) -> DataFrame:
    """Une ligne par écart : (payment_id, anomaly, expected_cents, actual_cents)."""
    settled = payments.filter("status = 'SETTLED'").select(
        F.col("id").alias("payment_id"), F.col("amount_cents").alias("expected_cents"))
    rejected = payments.filter("status = 'REJECTED'").select(F.col("id").alias("payment_id"))
    book = ledger.groupBy("payment_id").agg(
        F.sum(F.when(F.col("direction") == "D", F.col("amount_cents")).otherwise(0)).alias("debit"),
        F.sum(F.when(F.col("direction") == "C", F.col("amount_cents")).otherwise(0)).alias("credit"))
    # Agrégation d'abord : un doublon dans le fichier externe doit ressortir, pas multiplier les lignes.
    ext = clearing.groupBy("payment_id").agg(F.sum("amount_cents").alias("cleared"), F.count("*").alias("lines"))

    def rows(df, anomaly, expected, actual):
        return df.select("payment_id", F.lit(anomaly).alias("anomaly"),
                         expected.cast("bigint").alias("expected_cents"), actual.cast("bigint").alias("actual_cents"))

    null, exp = F.lit(None), F.col("expected_cents")
    with_book = settled.join(book, "payment_id", "left")
    with_ext = settled.join(ext, "payment_id", "left")
    return (
        rows(with_book.filter("debit IS NULL"), "MISSING_LEDGER", exp, null)
        .unionByName(rows(with_book.filter("debit <> expected_cents OR credit <> expected_cents"),
                          "LEDGER_AMOUNT", exp, F.col("debit")))
        .unionByName(rows(rejected.join(book, "payment_id"), "LEDGER_ON_REJECTED", F.lit(0), F.col("debit")))
        .unionByName(rows(with_ext.filter("cleared IS NULL"), "MISSING_CLEARING", exp, null))
        .unionByName(rows(with_ext.filter("lines > 1"), "DUPLICATE_CLEARING", exp, F.col("cleared")))
        .unionByName(rows(with_ext.filter("lines = 1 AND cleared <> expected_cents"),
                          "CLEARING_AMOUNT", exp, F.col("cleared")))
        .unionByName(rows(ext.join(settled, "payment_id", "left_anti"), "UNKNOWN_CLEARING", null, F.col("cleared"))))


def main() -> int:
    parser = argparse.ArgumentParser()
    for name in ("day", "input", "output"):
        parser.add_argument(f"--{name}", required=True)
    args = parser.parse_args()
    spark = SparkSession.builder.appName(f"titan-reconciliation-{args.day}").getOrCreate()

    def read(name, schema):
        # FAILFAST : une ligne illisible arrête le batch au lieu de devenir un NULL silencieux.
        return spark.read.csv(f"{args.input}/{name}.csv", schema=schema, header=True, mode="FAILFAST")

    payments = read("payments", PAYMENTS).cache()
    gaps = reconcile(payments, read("ledger", LEDGER), read("clearing", CLEARING)).cache()
    gaps.coalesce(1).write.mode("overwrite").option("header", True).csv(f"{args.output}/anomalies")
    summary = {"day": args.day, "payments": payments.count(), "anomalies": gaps.count(),
               "by_type": {r["anomaly"]: r["count"] for r in gaps.groupBy("anomaly").count().collect()}}
    spark.createDataFrame([(json.dumps(summary),)], ["value"]).coalesce(1).write.mode("overwrite").text(
        f"{args.output}/summary")
    print(json.dumps(summary))
    spark.stop()
    return 3 if summary["anomalies"] else 0


if __name__ == "__main__":
    sys.exit(main())
