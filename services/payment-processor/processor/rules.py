"""Règles de décision, pures et sans effet de bord : faciles à tester et à auditer."""

from dataclasses import dataclass

SINGLE_LIMIT_CENTS = 100_000_00      # 100 000 EUR par opération
VELOCITY_MAX = 20                    # paiements par débiteur et par minute


@dataclass(frozen=True)
class Account:
    iban: str
    status: str
    balance_cents: int


def decide(debtor: Account, creditor: Account, amount_cents: int, recent_count: int) -> str | None:
    """Renvoie le motif de rejet, ou None si le paiement est accepté."""
    if debtor.status != "ACTIVE":
        return "DEBTOR_NOT_ACTIVE"
    if creditor.status != "ACTIVE":
        return "CREDITOR_NOT_ACTIVE"
    if amount_cents > SINGLE_LIMIT_CENTS:
        return "LIMIT_EXCEEDED"
    if recent_count > VELOCITY_MAX:
        return "VELOCITY_FRAUD"
    if debtor.balance_cents < amount_cents:
        return "INSUFFICIENT_FUNDS"
    return None
