import asyncio
import struct

import pytest
from gateway.main import handle
from gateway.protocol import ProtocolError, decode_payment, encode_payment, frame
from processor.rules import SINGLE_LIMIT_CENTS, VELOCITY_MAX, Account, decide

OK = Account("A", "ACTIVE", 10_000_000_00)


@pytest.mark.parametrize(("debtor", "creditor", "amount", "recent", "expected"), [
    (OK, OK, SINGLE_LIMIT_CENTS, VELOCITY_MAX, None),
    (OK, OK, SINGLE_LIMIT_CENTS + 1, 1, "LIMIT_EXCEEDED"),
    (OK, OK, 1, VELOCITY_MAX + 1, "VELOCITY_FRAUD"),
    (Account("A", "BLOCKED", 100), OK, 1, 1, "DEBTOR_NOT_ACTIVE"),
    (OK, Account("B", "CLOSED", 0), 1, 1, "CREDITOR_NOT_ACTIVE"),
    (Account("A", "ACTIVE", 99), OK, 100, 1, "INSUFFICIENT_FUNDS"),
    (Account("A", "ACTIVE", 100), OK, 100, 1, None),
])
def test_decide(debtor, creditor, amount, recent, expected):
    assert decide(debtor, creditor, amount, recent) == expected


def test_protocol_round_trip():
    raw = encode_payment("REF00001", "FR76X", "DE89Y", 1234)
    assert struct.unpack(">I", raw[:4])[0] == len(raw) - 4
    assert decode_payment(raw[4:]) == {"reference": "REF00001", "debtor_iban": "FR76X", "creditor_iban": "DE89Y",
                                       "amount_cents": 1234}


@pytest.mark.parametrize("body", [
    b"", b"x" * 99, b"PAY2" + b"A" * 96, b"\xff" * 100,
    encode_payment("REF00001", "A", "B", 1)[4:-12] + b"-00000000001", encode_payment("court", "A", "B", 1)[4:]])
def test_protocol_refuses(body):
    with pytest.raises(ProtocolError):
        decode_payment(body)


def talk(*chunks):
    """Fait dialoguer un vrai client TCP avec le gestionnaire, sans l'API derrière."""
    async def run():
        server = await asyncio.start_server(lambda r, w: handle(r, w, lambda p: "OK|" + p["reference"]), "127.0.0.1", 0)
        async with server:
            reader, writer = await asyncio.open_connection(*server.sockets[0].getsockname())
            for chunk in chunks:
                writer.write(chunk)
                await writer.drain()
                await asyncio.sleep(0.01)
            writer.write_eof()
            data = await asyncio.wait_for(reader.read(), 5)
            writer.close()
            return data
    return asyncio.run(run())


def test_gateway_handles_split_and_pipelined_frames():
    one, two = encode_payment("REF00001", "A", "B", 1), encode_payment("REF00002", "A", "B", 1)
    assert talk(one[:2], one[2:50], one[50:] + two) == frame(b"OK|REF00001") + frame(b"OK|REF00002")


def test_gateway_cuts_oversized_frames():
    assert talk(struct.pack(">I", 2**31)) == b""
