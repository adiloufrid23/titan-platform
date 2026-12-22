"""Deux boucles : relais outbox -> Kafka, et consommateur -> règlement.

Livraison au moins une fois de bout en bout ; l'effet unique vient de l'idempotence
du règlement. Les messages illisibles partent en DLQ, les pannes de base sont réessayées."""

import json
import logging
import os
import signal
import sys
import threading
import time
from datetime import UTC, datetime

import psycopg
from confluent_kafka import Consumer, KafkaError, KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic
from prometheus_client import Counter, Gauge, Histogram, start_http_server

from .settlement import settle

PROCESSED = Counter("titan_payments_processed_total", "Paiements traités", ["outcome"])
DLQ = Counter("titan_dlq_messages_total", "Messages envoyés en DLQ")
PUBLISHED = Counter("titan_outbox_published_total", "Événements publiés", ["topic"])
DURATION = Histogram("titan_settlement_duration_seconds", "Durée d'un règlement")
LAST_LOOP = Gauge("titan_processor_last_loop_timestamp", "Dernier tour de boucle", ["loop"])

TOPIC_IN = "payments.requested"
TOPIC_DLQ = "payments.requested.dlq"
TOPICS = (TOPIC_IN, "payments.completed", TOPIC_DLQ)
stop = threading.Event()


class JsonFormatter(logging.Formatter):
    def format(self, record):
        doc = {"@timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
               "level": record.levelname, "service": "payment-processor",
               "message": record.getMessage(), **getattr(record, "ctx", {})}
        if record.exc_info:
            doc["stack_trace"] = self.formatException(record.exc_info)
        return json.dumps(doc, ensure_ascii=False)


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
log = logging.getLogger("titan.processor")
log.addHandler(handler)
log.setLevel(os.getenv("LOG_LEVEL", "INFO"))
log.propagate = False


def ensure_topics(conf: dict) -> None:
    replication = int(os.getenv("KAFKA_REPLICATION", "1"))
    admin = AdminClient(conf)
    for topic, future in admin.create_topics(
            [NewTopic(t, num_partitions=6, replication_factor=replication) for t in TOPICS]).items():
        try:
            future.result()
            log.info("topic créé", extra={"ctx": {"topic": topic}})
        except KafkaException as exc:
            if exc.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
                raise


def relay_batch(conn: psycopg.Connection, producer: Producer, limit: int = 200) -> int:
    """Publie un lot. Les lignes ne sont marquées qu'après l'accusé de réception du broker."""
    with conn.transaction(), conn.cursor() as cur:
        # Un seul relais actif à la fois : l'ordre des événements d'un compte est préservé.
        cur.execute("SELECT pg_try_advisory_xact_lock(hashtext('titan.outbox'))")
        if not cur.fetchone()[0]:
            return 0
        cur.execute("""SELECT id, topic, msg_key, payload FROM titan.outbox
                       WHERE published_at IS NULL ORDER BY id LIMIT %s""", (limit,))
        rows = cur.fetchall()
        if not rows:
            return 0
        failures: list = []
        for _, topic, key, payload in rows:
            producer.produce(topic, json.dumps(payload).encode(), key.encode(),
                             on_delivery=lambda err, _msg: failures.append(err) if err else None)
        if producer.flush(15) or failures:
            raise RuntimeError(f"publication Kafka incomplète: {failures[:1] or 'délai dépassé'}")
        cur.execute("UPDATE titan.outbox SET published_at = now() WHERE id = ANY(%s)", ([r[0] for r in rows],))
    for _, topic, _, _ in rows:
        PUBLISHED.labels(topic).inc()
    return len(rows)


def relay_loop(dsn: str, conf: dict) -> None:
    while not stop.is_set():
        try:
            producer = Producer({**conf, "enable.idempotence": True, "acks": "all", "linger.ms": 5,
                                 "message.timeout.ms": 10000})
            with psycopg.connect(dsn, autocommit=True) as conn:
                while not stop.is_set():
                    LAST_LOOP.labels("relay").set_to_current_time()
                    if relay_batch(conn, producer) == 0:
                        stop.wait(0.2)
        except (psycopg.OperationalError, KafkaException, RuntimeError):
            log.exception("relais outbox interrompu, nouvelle tentative")
            stop.wait(3)


def to_dlq(producer: Producer, msg, error: Exception) -> None:
    producer.produce(TOPIC_DLQ, msg.value(), msg.key(), headers={
        "error": str(error)[:500].encode(), "origin": f"{msg.topic()}/{msg.partition()}/{msg.offset()}".encode()})
    if producer.flush(15):
        raise RuntimeError("DLQ injoignable")
    DLQ.inc()


def consume_loop(dsn: str, conf: dict) -> None:
    consumer = Consumer({**conf, "group.id": "titan-settlement", "enable.auto.commit": False,
                         "auto.offset.reset": "earliest",
                         # Après un crash brutal, les partitions sont reprises en 15 s (45 par défaut).
                         "session.timeout.ms": 15000, "partition.assignment.strategy": "cooperative-sticky"})
    producer = Producer({**conf, "acks": "all"})
    consumer.subscribe([TOPIC_IN])
    conn = None
    try:
        while not stop.is_set():
            LAST_LOOP.labels("consumer").set_to_current_time()
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                log.warning("erreur kafka", extra={"ctx": {"error": str(msg.error())}})
                continue
            while not stop.is_set():
                try:
                    if conn is None or conn.closed:
                        conn = psycopg.connect(dsn, autocommit=True, connect_timeout=5)
                    event = json.loads(msg.value())
                    start = time.perf_counter()
                    with DURATION.time():
                        outcome = settle(conn, event)
                    PROCESSED.labels(outcome).inc()
                    log.info("paiement traité", extra={"ctx": {
                        "payment_id": event["payment_id"], "correlation_id": event.get("correlation_id"),
                        "outcome": outcome, "duration_ms": round((time.perf_counter() - start) * 1000, 2)}})
                    consumer.commit(msg, asynchronous=False)
                    break
                except psycopg.OperationalError:
                    # Panne passagère : on garde le message et l'offset, on ne perd rien.
                    log.exception("base indisponible, nouvelle tentative")
                    if conn is not None:
                        conn.close()
                    conn = None
                    LAST_LOOP.labels("consumer").set_to_current_time()
                    stop.wait(3)
                except (ValueError, KeyError, TypeError, psycopg.DataError) as exc:
                    log.exception("message invalide envoyé en DLQ")
                    to_dlq(producer, msg, exc)
                    consumer.commit(msg, asynchronous=False)
                    break
    finally:
        consumer.close()


def main() -> None:
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    dsn = os.environ["DATABASE_URL"]
    conf = {"bootstrap.servers": os.environ["KAFKA_BOOTSTRAP"]}
    start_http_server(int(os.getenv("METRICS_PORT", "9100")))
    ensure_topics(conf)
    relay = threading.Thread(target=relay_loop, args=(dsn, conf), name="relay")
    relay.start()
    try:
        consume_loop(dsn, conf)
    finally:
        stop.set()
        relay.join(20)
    log.info("arrêt propre")


if __name__ == "__main__":
    main()
