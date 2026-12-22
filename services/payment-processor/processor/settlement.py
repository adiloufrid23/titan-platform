"""Règlement d'un paiement en une transaction : verrous, décision, soldes, écritures."""

import psycopg
from psycopg.types.json import Jsonb

from .rules import Account, decide


def settle(conn: psycopg.Connection, event: dict) -> str:
    """Idempotent : renvoie SETTLED, REJECTED ou DUPLICATE."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(
            """SELECT debtor_iban, creditor_iban, amount_cents, status, correlation_id, created_at
               FROM titan.payments WHERE id = %s FOR NO KEY UPDATE""", (event["payment_id"],))
        row = cur.fetchone()
        if row is None:
            raise ValueError(f"paiement inconnu: {event['payment_id']}")
        # La base fait foi, pas le message : un événement falsifié ne change pas un montant.
        debtor_iban, creditor_iban, amount, status, correlation_id, created_at = row
        if status != "PENDING":
            return "DUPLICATE"

        # NO KEY UPDATE et non UPDATE : compatible avec les verrous KEY SHARE que les clés étrangères
        # posent à chaque INSERT de l'API. Avec FOR UPDATE, interblocage sous charge (docs/post-mortem-001.md).
        # Verrous toujours pris dans le même ordre (tri par IBAN) : pas d'interblocage A->B / B->A.
        cur.execute(
            """SELECT iban, status, balance_cents FROM titan.accounts
               WHERE iban = ANY(%s) ORDER BY iban FOR NO KEY UPDATE""", ([debtor_iban, creditor_iban],))
        accounts = {r[0]: Account(*r) for r in cur.fetchall()}
        cur.execute(
            """SELECT count(*) FROM titan.payments
               WHERE debtor_iban = %s AND created_at > %s - INTERVAL '1 minute' AND created_at <= %s""",
            (debtor_iban, created_at, created_at))
        recent = cur.fetchone()[0]

        reason = decide(accounts[debtor_iban], accounts[creditor_iban], amount, recent)
        if reason:
            outcome = "REJECTED"
            cur.execute("UPDATE titan.payments SET status = 'REJECTED', reject_reason = %s WHERE id = %s",
                        (reason, event["payment_id"]))
        else:
            outcome = "SETTLED"
            for iban, delta, direction in ((debtor_iban, -amount, "D"), (creditor_iban, amount, "C")):
                cur.execute("""UPDATE titan.accounts SET balance_cents = balance_cents + %s,
                               updated_at = now() WHERE iban = %s""", (delta, iban))
                cur.execute("""INSERT INTO titan.ledger_entries (payment_id, iban, direction, amount_cents)
                               VALUES (%s, %s, %s, %s)""", (event["payment_id"], iban, direction, amount))
            cur.execute("UPDATE titan.payments SET status = 'SETTLED', settled_at = now() WHERE id = %s",
                        (event["payment_id"],))
        cur.execute("INSERT INTO titan.outbox (topic, msg_key, payload) VALUES ('payments.completed', %s, %s)",
                    (debtor_iban, Jsonb({"payment_id": event["payment_id"], "status": outcome,
                                         "reason": reason, "correlation_id": correlation_id})))
        return outcome
