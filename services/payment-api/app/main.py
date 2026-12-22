"""API REST de paiements : validation, idempotence, métriques, logs JSON corrélés."""

import hmac
import json
import logging
import os
import re
import sys
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from psycopg import OperationalError
from psycopg_pool import ConnectionPool, PoolTimeout

from .models import Payment, PaymentRequest
from .repository import IdempotencyConflict, PaymentRepository, UnknownAccount

REQUESTS = Counter("titan_http_requests_total", "Requêtes HTTP", ["method", "route", "status"])
LATENCY = Histogram("titan_http_request_duration_seconds", "Latence HTTP", ["route"],
                    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5))
CREATED = Counter("titan_payments_created_total", "Paiements acceptés", ["channel"])
HEALTH = {
    name: Gauge(f"titan_payments_{name}", help_text)
    for name, help_text in {
        "pending": "Paiements en attente",
        "stuck": "Paiements en attente depuis plus de 5 minutes",
        "outbox_backlog": "Événements non publiés dans Kafka",
    }.items()
}


class JsonFormatter(logging.Formatter):
    def format(self, record):
        doc = {
            "@timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "service": "payment-api",
            "message": record.getMessage(),
            **getattr(record, "ctx", {}),
        }
        if record.exc_info:
            doc["stack_trace"] = self.formatException(record.exc_info)
        return json.dumps(doc, ensure_ascii=False)


handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(JsonFormatter())
log = logging.getLogger("titan.api")
log.addHandler(handler)
log.setLevel(os.getenv("LOG_LEVEL", "INFO"))
log.propagate = False


def create_app(repository=None, api_key: str | None = None) -> FastAPI:
    api_key = api_key or os.environ["API_KEY"]

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if repository is not None:
            app.state.repo = repository
            yield
            return
        with ConnectionPool(os.environ["DATABASE_URL"], min_size=2, max_size=10, timeout=5,
                            open=False) as pool:
            app.state.repo = PaymentRepository(pool)
            yield

    app = FastAPI(title="TITAN Payment API", version="1.0.0", lifespan=lifespan)

    def repo(request: Request):
        return request.app.state.repo

    def authenticate(x_api_key: str = Header()):
        # Comparaison en temps constant : ne révèle rien par la durée de réponse.
        if not hmac.compare_digest(x_api_key.encode(), api_key.encode()):
            raise HTTPException(401, "clé API invalide")

    @app.middleware("http")
    async def observe(request: Request, call_next):
        supplied = request.headers.get("x-correlation-id", "")
        # Filtrage strict : cette valeur finit dans les logs et dans Kafka.
        cid = supplied if re.fullmatch(r"[\w-]{8,64}", supplied, re.ASCII) else str(uuid4())
        request.state.correlation_id = cid
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["x-correlation-id"] = cid
            return response
        except (OperationalError, PoolTimeout):
            status = 503
            log.exception("base de données indisponible", extra={"ctx": {"correlation_id": cid}})
            return Response('{"detail":"service momentanément indisponible"}', 503,
                            {"retry-after": "5", "x-correlation-id": cid}, "application/json")
        finally:
            elapsed = time.perf_counter() - start
            # Gabarit de route et non URL brute : cardinalité des métriques bornée.
            route = getattr(request.scope.get("route"), "path", "inconnue")
            REQUESTS.labels(request.method, route, status).inc()
            LATENCY.labels(route).observe(elapsed)
            if not route.startswith(("/health", "/metrics")):
                log.info("requête http", extra={"ctx": {
                    "correlation_id": cid, "method": request.method, "route": route,
                    "status": status, "duration_ms": round(elapsed * 1000, 2)}})

    @app.post("/v1/payments", response_model=Payment, status_code=202,
              dependencies=[Depends(authenticate)])
    def create_payment(body: PaymentRequest, request: Request, response: Response,
                       idempotency_key: str = Header(min_length=8, max_length=128),
                       store=Depends(repo)):
        try:
            row, created = store.create(body, idempotency_key, request.state.correlation_id)
        except IdempotencyConflict:
            raise HTTPException(409, "clé d'idempotence déjà utilisée avec un autre contenu") from None
        except UnknownAccount:
            raise HTTPException(422, "compte inconnu") from None
        if created:
            CREATED.labels(body.channel).inc()
        else:
            response.status_code = 200
            response.headers["idempotent-replay"] = "true"
        return row

    @app.get("/v1/payments/{payment_id}", response_model=Payment, dependencies=[Depends(authenticate)])
    def get_payment(payment_id: UUID, store=Depends(repo)):
        row = store.get(payment_id)
        if row is None:
            raise HTTPException(404, "paiement introuvable")
        return row

    @app.get("/health/live")
    def live():
        return {"status": "UP"}

    @app.get("/health/ready")
    def ready(store=Depends(repo)):
        return {"status": "UP", "checks": store.health()}

    @app.get("/metrics", include_in_schema=False)
    def metrics(store=Depends(repo)):
        try:
            health = store.health()
            for name, gauge in HEALTH.items():
                gauge.set(health[name])
        except (OperationalError, PoolTimeout):
            # Les compteurs HTTP restent exposés pendant une panne de base.
            for gauge in HEALTH.values():
                gauge.set(float("nan"))
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app
