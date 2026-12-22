"""Diagnostic déterministe, sans IA : utilisable quand le modèle est injoignable ou interdit.

    python -m titan_aiops.triage"""

import json
import sys

from . import tools

# Ordre = causalité : la première règle vérifiée est la cause la plus en amont.
RULES = (
    ("TargetDown", "Un composant est arrêté ; les autres alertes en sont probablement la conséquence."),
    ("PostgresConnectionsHigh", "PostgreSQL sature ; l'API et le processeur attendent une connexion."),
    ("OutboxBacklog", "Le relais ne publie plus : Kafka ou le processeur est en cause."),
    ("KafkaConsumerLag", "Le consommateur ne suit plus le débit entrant."),
    ("PaymentsStuck", "Des paiements ne sont plus réglés."),
    ("DeadLetterReceived", "Un émetteur produit des messages invalides."),
    ("ApiErrorBudgetBurn", "L'API renvoie trop d'erreurs 5xx."),
    ("ApiLatencyHigh", "L'API est lente."),
    ("FraudSpike", "Le taux de rejet est anormal."),
)


def diagnose(alerts: list[dict]) -> dict:
    firing = {a["labels"]["alertname"]: a for a in alerts if a["state"] == "firing"}
    for name, cause in RULES:
        if name in firing:
            alert = firing[name]
            return {"status": "INCIDENT", "root_alert": name, "service": alert["labels"].get("service"),
                    "cause": cause, "runbook": alert["annotations"].get("runbook"),
                    "secondary": sorted(set(firing) - {name})}
    return {"status": "OK" if not firing else "INCONNU", "secondary": sorted(firing)}


if __name__ == "__main__":
    result = diagnose(json.loads(tools.get_active_alerts()))
    result["business"] = json.loads(tools.get_payment_health())
    print(json.dumps(result, indent=2, ensure_ascii=False))
    sys.exit(0 if result["status"] == "OK" else 2)
