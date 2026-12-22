#!/usr/bin/env python3
"""Injecteur de charge : mesure débit et latence de l'API. Usage : load.py [secondes] [clients]

Les paiements au-delà de 20 par minute et par débiteur sont rejetés par la règle de vélocité :
c'est attendu, on mesure ici l'acceptation et le traitement, pas le taux de règlement."""

import http.client
import json
import ssl
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
IBANS = ("FR7630001007941234567890185", "FR7630004000031234567890143", "DE89370400440532013000")


def client(index: int, deadline: float, key: str) -> tuple[list[float], int]:
    context = ssl.create_default_context(cafile=ROOT / "deploy/apache/certs/server.crt")
    conn = http.client.HTTPSConnection("localhost", 8443, timeout=10, context=context)
    body = json.dumps({"debtor_iban": IBANS[index % 3], "creditor_iban": IBANS[(index + 1) % 3], "amount_cents": 1})
    times, errors = [], 0
    while time.perf_counter() < deadline:
        headers = {"content-type": "application/json", "x-api-key": key, "idempotency-key": str(uuid4())}
        start = time.perf_counter()
        try:
            conn.request("POST", "/v1/payments", body, headers)
            response = conn.getresponse()
            response.read()
            errors += response.status != 202
        except (OSError, http.client.HTTPException):
            errors += 1
            conn.close()
        times.append(time.perf_counter() - start)
    return times, errors


def main() -> int:
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    clients = int(sys.argv[2]) if len(sys.argv) > 2 else 16
    env = (ROOT / ".env").read_text(encoding="utf-8").splitlines()
    key = next(line.split("=", 1)[1] for line in env if line.startswith("API_KEY="))
    deadline = time.perf_counter() + seconds
    with ThreadPoolExecutor(clients) as pool:
        results = list(pool.map(lambda i: client(i, deadline, key), range(clients)))
    times = sorted(t for ts, _ in results for t in ts)
    errors = sum(e for _, e in results)
    p50, p95, p99 = (times[min(int(len(times) * q), len(times) - 1)] * 1000 for q in (0.5, 0.95, 0.99))
    print(f"{len(times)} requêtes, {len(times) / seconds:.0f}/s, {errors} erreur(s), "
          f"p50 {p50:.0f} ms, p95 {p95:.0f} ms, p99 {p99:.0f} ms")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
