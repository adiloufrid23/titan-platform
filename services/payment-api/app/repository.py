"""Accès PostgreSQL. Le paiement et son événement sont écrits dans la même
transaction (pattern outbox) : jamais l'un sans l'autre, même si Kafka est arrêté."""

import hashlib
import json
from uuid import UUID, uuid4

from psycopg import errors
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from .models import PaymentRequest

TOPIC = "payments.requested"
COLUMNS = (
    "id, debtor_iban, creditor_iban, amount_cents, currency, channel, status, "
    "reject_reason, correlation_id, created_at, settled_at"
)


class IdempotencyConflict(Exception):
    """Même clé d'idempotence, contenu différent."""


class UnknownAccount(Exception):
    """Un des comptes n'existe pas."""


class PaymentRepository:
    def __init__(self, pool: ConnectionPool):
        self.pool = pool

    def create(self, req: PaymentRequest, key: str, correlation_id: str) -> tuple[dict, bool]:
        """Renvoie (paiement, créé). `créé` vaut False pour un rejeu."""
        body = req.model_dump()
        digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        payment_id = uuid4()
        try:
            with self.pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    f"""INSERT INTO titan.payments
                        (id, idempotency_key, request_hash, debtor_iban, creditor_iban,
                         amount_cents, currency, channel, correlation_id)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (idempotency_key) DO NOTHING
                        RETURNING {COLUMNS}""",  # noqa: S608 - constante interne
                    (payment_id, key, digest, req.debtor_iban, req.creditor_iban,
                     req.amount_cents, req.currency, req.channel, correlation_id),
                )
                row = cur.fetchone()
                if row:
                    event = {"payment_id": str(payment_id), "correlation_id": correlation_id, **body}
                    # Clé = compte débiteur : ordre garanti par compte dans Kafka.
                    cur.execute(
                        "INSERT INTO titan.outbox (topic, msg_key, payload) VALUES (%s, %s, %s)",
                        (TOPIC, req.debtor_iban, Jsonb(event)),
                    )
                    return row, True
                cur.execute(
                    f"SELECT request_hash, {COLUMNS} FROM titan.payments WHERE idempotency_key = %s",  # noqa: S608
                    (key,),
                )
                row = cur.fetchone()
                if row.pop("request_hash") != digest:
                    raise IdempotencyConflict
                return row, False
        except errors.ForeignKeyViolation as exc:
            raise UnknownAccount from exc

    def get(self, payment_id: UUID) -> dict | None:
        with self.pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(f"SELECT {COLUMNS} FROM titan.payments WHERE id = %s", (payment_id,))  # noqa: S608
            return cur.fetchone()

    def health(self) -> dict:
        with self.pool.connection(timeout=2) as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT * FROM titan.v_payment_health")
            return cur.fetchone()
