"""Webhook Alertmanager -> ServiceNow : ouvre, déduplique et résout les incidents."""

import json
import sys
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .itsm import ItsmClient


def log(level: str, message: str, **ctx) -> None:
    print(json.dumps({"@timestamp": datetime.now(UTC).isoformat(), "level": level, "service": "itsm-bridge",
                      "message": message, **ctx}, ensure_ascii=False), file=sys.stdout, flush=True)


def process(payload: dict, client: ItsmClient) -> list[str]:
    actions = []
    for alert in payload["alerts"]:
        labels, notes = alert["labels"], alert.get("annotations", {})
        correlation = f"{labels['alertname']}:{alert['fingerprint']}"
        if alert["status"] == "firing":
            incident = client.open_incident(
                f"[{labels.get('service', '?')}] {notes.get('summary', labels['alertname'])}",
                f"Runbook : docs/runbooks/{notes.get('runbook', 'aucun')}.md\nDébut : {alert['startsAt']}\n"
                f"Étiquettes : {json.dumps(labels, sort_keys=True)}",
                labels.get("severity", ""), correlation)
            actions.append(f"open {incident['number']}")
        elif incident := client.find_open(correlation):
            client.resolve(incident["sys_id"], f"Alerte levée automatiquement à {alert['endsAt']}")
            actions.append(f"resolve {incident['number']}")
    return actions


class Handler(BaseHTTPRequestHandler):
    client: ItsmClient

    def do_POST(self):
        try:
            length = int(self.headers.get("content-length", 0))
            if self.path != "/alerts" or length > 1_000_000:
                return self.send_error(404)
            for action in process(json.loads(self.rfile.read(length)), self.client):
                log("INFO", "incident", action=action)
            self.send_response(204)
            self.end_headers()
        except (KeyError, ValueError) as exc:
            log("ERROR", "alerte illisible", error=repr(exc))
            self.send_error(400)
        except OSError as exc:
            # 503 : Alertmanager réessaiera de lui-même.
            log("ERROR", "ITSM injoignable", error=str(exc))
            self.send_error(503)

    def do_GET(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    Handler.client = ItsmClient()
    log("INFO", "pont ITSM prêt")
    ThreadingHTTPServer(("0.0.0.0", 8095), Handler).serve_forever()  # noqa: S104
