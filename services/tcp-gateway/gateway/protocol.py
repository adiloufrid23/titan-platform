"""Protocole historique : trame = longueur (4 octets, big-endian) + corps ASCII à champs fixes.

    pos  0- 3  type      PAY1
    pos  4-19  référence 16 car. (sert de clé d'idempotence)
    pos 20-53  débiteur  34 car. complétés par des espaces
    pos 54-87  créditeur 34 car.
    pos 88-99  montant   12 chiffres, en centimes
"""

import struct

BODY_LEN = 100
MAX_FRAME = 4096


class ProtocolError(ValueError):
    pass


def frame(body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + body


def encode_payment(reference: str, debtor: str, creditor: str, amount_cents: int) -> bytes:
    body = f"PAY1{reference:<16}{debtor:<34}{creditor:<34}{amount_cents:012d}".encode("ascii")
    if len(body) != BODY_LEN:
        raise ProtocolError("champ trop long")
    return frame(body)


def decode_payment(body: bytes) -> dict:
    if len(body) != BODY_LEN:
        raise ProtocolError(f"longueur {len(body)} au lieu de {BODY_LEN}")
    try:
        text = body.decode("ascii")
    except UnicodeDecodeError as exc:
        raise ProtocolError("caractère non ASCII") from exc
    if text[:4] != "PAY1":
        raise ProtocolError("type de message inconnu")
    reference, amount = text[4:20].strip(), text[88:100]
    if len(reference) < 8 or not reference.isalnum():
        raise ProtocolError("référence invalide")
    if not amount.isdigit():
        raise ProtocolError("montant invalide")
    return {"reference": reference, "debtor_iban": text[20:54].strip(),
            "creditor_iban": text[54:88].strip(), "amount_cents": int(amount)}
