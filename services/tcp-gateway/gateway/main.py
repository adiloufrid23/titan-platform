"""Passerelle TCP -> REST pour les clients historiques. Réponse : OK|id ou KO|code."""

import asyncio
import json
import os
import struct
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime

from .protocol import MAX_FRAME, ProtocolError, decode_payment, frame

IDLE_TIMEOUT = 60


def log(level: str, message: str, **ctx) -> None:
    print(json.dumps({"@timestamp": datetime.now(UTC).isoformat(), "level": level,
                      "service": "tcp-gateway", "message": message, **ctx}, ensure_ascii=False),
          file=sys.stdout, flush=True)


def forward(payment: dict) -> str:
    """Appel bloquant, exécuté dans un thread."""
    reference = payment.pop("reference")
    request = urllib.request.Request(  # noqa: S310 - URL fixée par la configuration
        os.environ["API_URL"] + "/v1/payments", json.dumps({**payment, "channel": "TCP"}).encode(),
        {"content-type": "application/json", "x-api-key": os.environ["API_KEY"],
         "idempotency-key": f"tcp-{reference}"})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:  # noqa: S310
            return "OK|" + json.load(response)["id"]
    except urllib.error.HTTPError as exc:
        return f"KO|HTTP{exc.code}"
    except OSError:
        return "KO|UNAVAILABLE"


async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, send=forward) -> None:
    peer = writer.get_extra_info("peername")
    try:
        while True:
            header = await asyncio.wait_for(reader.readexactly(4), IDLE_TIMEOUT)
            (length,) = struct.unpack(">I", header)
            if length > MAX_FRAME:
                # Flux désynchronisé ou hostile : on coupe sans allouer la mémoire demandée.
                log("WARNING", "trame trop grande", peer=str(peer), length=length)
                break
            body = await asyncio.wait_for(reader.readexactly(length), 10)
            try:
                answer = await asyncio.to_thread(send, decode_payment(body))
            except ProtocolError as exc:
                answer = "KO|FORMAT"
                log("WARNING", "trame invalide", peer=str(peer), error=str(exc))
            writer.write(frame(answer.encode()))
            await writer.drain()
            log("INFO", "trame traitée", peer=str(peer), answer=answer[:2])
    except (asyncio.IncompleteReadError, TimeoutError, ConnectionError):
        pass
    finally:
        writer.close()


async def main() -> None:
    server = await asyncio.start_server(handle, "0.0.0.0", int(os.getenv("PORT", "7000")))  # noqa: S104
    log("INFO", "passerelle prête")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
