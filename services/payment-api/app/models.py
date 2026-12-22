"""Contrats d'entrée/sortie de l'API et validation IBAN (ISO 13616)."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def check_iban(value: str) -> str:
    iban = value.replace(" ", "").upper()
    if not (iban.isascii() and iban.isalnum() and 14 <= len(iban) <= 34):
        raise ValueError("format IBAN invalide")
    # Clé de contrôle : modulo 97 doit valoir 1.
    if int("".join(str(int(c, 36)) for c in iban[4:] + iban[:4])) % 97 != 1:
        raise ValueError("clé de contrôle IBAN invalide")
    return iban


Iban = Annotated[str, AfterValidator(check_iban)]


class PaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    debtor_iban: Iban
    creditor_iban: Iban
    amount_cents: int = Field(gt=0, le=100_000_000_00, strict=True)
    currency: Literal["EUR"] = "EUR"
    channel: Literal["API", "TCP", "BATCH"] = "API"

    @model_validator(mode="after")
    def distinct_accounts(self):
        if self.debtor_iban == self.creditor_iban:
            raise ValueError("débiteur et créditeur identiques")
        return self


class Payment(BaseModel):
    id: UUID
    debtor_iban: str
    creditor_iban: str
    amount_cents: int
    currency: str
    channel: str
    status: str
    reject_reason: str | None
    correlation_id: str
    created_at: datetime
    settled_at: datetime | None
