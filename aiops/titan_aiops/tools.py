"""Outils d'exploitation partagés par le serveur MCP et l'agent.

Principe : l'IA ne reçoit ni shell, ni SQL libre, ni identifiants. Elle dispose de requêtes
figées et bornées, d'un compte SQL en lecture seule, et d'une liste blanche d'actions."""

import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from .itsm import ItsmClient

RUNBOOKS = Path(os.getenv("RUNBOOKS_DIR", Path(__file__).resolve().parents[2] / "docs/runbooks"))
RESTARTABLE = ("payment-api", "payment-processor", "tcp-gateway")
IBAN = re.compile(r"\b([A-Z]{2}\d{2})[A-Z0-9]{6,26}([A-Z0-9]{4})\b")


def mask(text: str) -> str:
    """Aucun IBAN complet ne sort vers un modèle de langage."""
    return IBAN.sub(r"\1****\2", text)


def _json(value) -> str:
    return mask(json.dumps(value, ensure_ascii=False, default=str))


def _http(url: str, body: dict | None = None) -> dict:
    request = urllib.request.Request(url, json.dumps(body).encode() if body else None,  # noqa: S310
                                     {"content-type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - URL de configuration
        return json.load(response)


def _query(sql: str, params: tuple = ()) -> list[dict]:
    with psycopg.connect(os.environ["READONLY_DATABASE_URL"], connect_timeout=5, row_factory=dict_row) as conn:
        return conn.execute(sql, params).fetchall()


def get_active_alerts() -> str:
    """Liste les alertes Prometheus en cours, avec leur gravité et leur runbook. À appeler en premier."""
    alerts = _http(os.environ["PROMETHEUS_URL"] + "/api/v1/alerts")["data"]["alerts"]
    return _json([{"state": a["state"], "since": a["activeAt"], "labels": a["labels"],
                   "annotations": a["annotations"]} for a in alerts])


def query_metrics(promql: str) -> str:
    """Exécute une requête PromQL instantanée (lecture seule). Au plus 50 séries renvoyées.

    Args:
        promql: Expression PromQL, par exemple titan:http_latency_p95:rate5m
    """
    query = urllib.parse.urlencode({"query": promql, "timeout": "5s"})
    result = _http(f"{os.environ['PROMETHEUS_URL']}/api/v1/query?{query}")["data"]["result"]
    return _json({"series": len(result), "result": result[:50]})


def search_logs(text: str = "", service: str = "", level: str = "", correlation_id: str = "",
                minutes: int = 30) -> str:
    """Cherche dans les logs centralisés, du plus récent au plus ancien (30 lignes maximum).

    Args:
        text: Mots à chercher dans le message ou la pile d'appels.
        service: payment-api, payment-processor, tcp-gateway, apache ou itsm-bridge.
        level: INFO, WARNING ou ERROR.
        correlation_id: Suit une requête précise à travers tous les services.
        minutes: Profondeur de recherche, de 1 à 1440.
    """
    filters: list[dict] = [{"range": {"@timestamp": {"gte": f"now-{max(1, min(minutes, 1440))}m"}}}]
    filters += [{"term": {k: v}} for k, v in
                (("service", service), ("level", level), ("correlation_id", correlation_id)) if v]
    if text:
        filters.append({"multi_match": {"query": text, "fields": ["message", "stack_trace"]}})
    hits = _http(os.environ["OPENSEARCH_URL"] + "/titan-logs-*/_search", {
        "size": 30, "sort": [{"@timestamp": "desc"}], "query": {"bool": {"filter": filters}},
        "_source": ["@timestamp", "service", "level", "message", "correlation_id", "payment_id", "status",
                    "outcome", "duration_ms", "stack_trace"]})["hits"]
    lines = [h["_source"] for h in hits["hits"]]
    for line in lines:
        if "stack_trace" in line:
            line["stack_trace"] = line["stack_trace"][-600:]
    return _json({"total": hits["total"]["value"], "lines": lines})


def get_payment_health() -> str:
    """État métier : en attente, bloqués, outbox, motifs de rejet sur une heure, équilibre comptable."""
    return _json({
        "health": _query("SELECT * FROM titan.v_payment_health")[0],
        "rejections_1h": _query("""SELECT reject_reason, count(*) FROM titan.payments
            WHERE status = 'REJECTED' AND created_at > now() - INTERVAL '1 hour' GROUP BY 1 ORDER BY 2 DESC"""),
        "ledger_imbalances": _query("SELECT count(*) AS n FROM titan.v_ledger_imbalance")[0]["n"]})


def get_payment(payment_id: str) -> str:
    """Détail d'un paiement et de ses écritures comptables. Les IBAN sont masqués.

    Args:
        payment_id: Identifiant UUID du paiement.
    """
    key = UUID(payment_id)
    return _json({"payment": _query("""SELECT id, debtor_iban, creditor_iban, amount_cents, channel, status,
                      reject_reason, correlation_id, created_at, settled_at FROM titan.payments WHERE id = %s""", (key,)),
                  "ledger": _query("""SELECT iban, direction, amount_cents, booked_at
                      FROM titan.ledger_entries WHERE payment_id = %s""", (key,))})


def get_database_locks() -> str:
    """Sessions PostgreSQL bloquées et transactions ouvertes depuis plus de 30 secondes."""
    return _json({
        "blocked": _query("""SELECT pid, pg_blocking_pids(pid) AS blocked_by, now() - query_start AS waiting,
            left(query, 120) AS query FROM pg_stat_activity WHERE cardinality(pg_blocking_pids(pid)) > 0 LIMIT 20"""),
        "long_transactions": _query("""SELECT pid, usename, application_name, state, now() - xact_start AS age,
            left(query, 120) AS query FROM pg_stat_activity
            WHERE xact_start < now() - INTERVAL '30 seconds' ORDER BY xact_start LIMIT 20""")})


def list_runbooks() -> str:
    """Liste les procédures d'exploitation disponibles."""
    return _json({p.stem: p.read_text(encoding="utf-8").splitlines()[0].lstrip("# ")
                  for p in sorted(RUNBOOKS.glob("RB-*.md"))})


def read_runbook(name: str) -> str:
    """Lit une procédure d'exploitation.

    Args:
        name: Nom exact renvoyé par list_runbooks, par exemple RB-05-kafka-lag
    """
    # Comparaison à la liste existante : aucune traversée de répertoire possible.
    for path in RUNBOOKS.glob("RB-*.md"):
        if path.stem == name:
            return path.read_text(encoding="utf-8")
    raise ValueError("runbook inconnu, voir list_runbooks")


def create_incident(title: str, description: str, severity: str, correlation_id: str) -> str:
    """Ouvre un incident ServiceNow, ou renvoie celui déjà ouvert pour la même corrélation.

    Args:
        title: Titre court et factuel.
        description: Constat, impact, cause probable et preuves.
        severity: critical ou warning.
        correlation_id: Clé de déduplication stable, par exemple NomAlerte:service
    """
    if severity not in ("critical", "warning"):
        raise ValueError("severity doit valoir critical ou warning")
    if not re.fullmatch(r"[\w.:-]{3,100}", correlation_id):
        raise ValueError("correlation_id invalide")
    incident = ItsmClient().open_incident(mask(title), mask(description), severity, correlation_id)
    return _json({"number": incident["number"], "sys_id": incident["sys_id"], "state": incident["state"]})


def restart_service(service: str, reason: str) -> str:
    """Redémarrage progressif d'un déploiement Kubernetes, sans coupure. Modifie la production.

    Args:
        service: payment-api, payment-processor ou tcp-gateway.
        reason: Justification, conservée dans l'annotation du déploiement.
    """
    if service not in RESTARTABLE:
        raise ValueError(f"service non autorisé, choix possibles : {', '.join(RESTARTABLE)}")
    namespace = os.getenv("K8S_NAMESPACE", "titan")
    out = ""
    for args in (["annotate", f"deployment/{service}", f"titan.io/restart-reason={reason[:200]}", "--overwrite"],
                 ["rollout", "restart", f"deployment/{service}"],
                 ["rollout", "status", f"deployment/{service}", "--timeout=120s"]):
        # Liste d'arguments, jamais de shell : `reason` ne peut pas injecter de commande.
        done = subprocess.run(["kubectl", "-n", namespace, *args], capture_output=True, text=True, timeout=150)  # noqa: S603, S607
        if done.returncode:
            raise RuntimeError(done.stderr.strip()[-500:])
        out += done.stdout
    return out


READ_TOOLS = (get_active_alerts, query_metrics, search_logs, get_payment_health, get_payment,
              get_database_locks, list_runbooks, read_runbook)
WRITE_TOOLS = (create_incident, restart_service)
