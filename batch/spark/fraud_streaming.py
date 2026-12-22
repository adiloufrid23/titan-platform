"""Détection en continu : débiteurs qui multiplient les paiements juste sous le plafond.

    spark-submit --packages org.apache.spark:spark-sql-kafka-0-10_2.13:<version> fraud_streaming.py"""

import os

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

EVENT = "payment_id string, correlation_id string, debtor_iban string, creditor_iban string, amount_cents bigint"
LIMIT_CENTS = 100_000_00


def suspicious_windows(events: DataFrame) -> DataFrame:
    """Au moins 3 paiements entre 90 et 100 % du plafond, en 10 minutes glissantes, par débiteur."""
    near = events.filter((F.col("amount_cents") >= 0.9 * LIMIT_CENTS) & (F.col("amount_cents") <= LIMIT_CENTS))
    return (near.withWatermark("event_time", "5 minutes")
            .groupBy(F.window("event_time", "10 minutes", "1 minute"), "debtor_iban")
            .agg(F.count("*").alias("payments"), F.sum("amount_cents").alias("total_cents"))
            .filter("payments >= 3"))


def main() -> None:
    spark = SparkSession.builder.appName("titan-fraud-streaming").getOrCreate()
    bootstrap = os.environ["KAFKA_BOOTSTRAP"]
    raw = (spark.readStream.format("kafka").option("kafka.bootstrap.servers", bootstrap)
           .option("subscribe", "payments.requested").option("startingOffsets", "latest").load())
    events = raw.select(F.from_json(F.col("value").cast("string"), EVENT).alias("e"),
                        F.col("timestamp").alias("event_time")).select("e.*", "event_time")
    (suspicious_windows(events)
     .select(F.col("debtor_iban").alias("key"), F.to_json(F.struct("*")).alias("value"))
     .writeStream.format("kafka").option("kafka.bootstrap.servers", bootstrap).option("topic", "fraud.alerts")
     .option("checkpointLocation", os.environ["CHECKPOINT_DIR"]).outputMode("append").start().awaitTermination())


if __name__ == "__main__":
    main()
