"""Simulateur ServiceNow + Jira : mêmes chemins et mêmes formes de réponse que les
vraies API (Table API, REST v2), en mémoire. Permet de tester l'intégration sans licence."""

import base64
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote
from uuid import uuid4

LOCK = threading.Lock()
INCIDENTS: dict[str, dict] = {}
ISSUES: dict[str, dict] = {}
# Identifiants factices, propres au simulateur.
EXPECTED = "Basic " + base64.b64encode(b"titan:titan-demo").decode()


class Handler(BaseHTTPRequestHandler):
    def reply(self, status: int, body) -> None:
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def body(self) -> dict:
        return json.loads(self.rfile.read(int(self.headers.get("content-length", 0))) or b"{}")

    def handle_request(self) -> None:
        path, _, query = self.path.partition("?")
        if path == "/health":
            return self.reply(200, {"status": "UP"})
        if self.headers.get("authorization") != EXPECTED:
            return self.reply(401, {"error": {"message": "User Not Authenticated"}})
        with LOCK:
            if path == "/api/now/table/incident":
                if self.command == "POST":
                    data = self.body()
                    record = {"sys_id": uuid4().hex, "number": f"INC{len(INCIDENTS) + 1:07d}",
                              "state": "1", **data}
                    INCIDENTS[record["sys_id"]] = record
                    return self.reply(201, {"result": record})
                match = re.search(r"correlation_id=([\w.:-]+)", unquote(query))
                found = [i for i in INCIDENTS.values()
                         if not match or i.get("correlation_id") == match[1]]
                return self.reply(200, {"result": found})
            if match := re.fullmatch(r"/api/now/table/incident/(\w+)", path):
                record = INCIDENTS.get(match[1])
                if record is None:
                    return self.reply(404, {"error": {"message": "No Record found"}})
                if self.command == "PATCH":
                    record.update(self.body())
                return self.reply(200, {"result": record})
            if path == "/rest/api/2/issue" and self.command == "POST":
                fields = self.body()["fields"]
                key = f"{fields['project']['key']}-{len(ISSUES) + 1}"
                ISSUES[key] = {"id": str(10000 + len(ISSUES)), "key": key, "fields": fields}
                return self.reply(201, {"id": ISSUES[key]["id"], "key": key})
            if match := re.fullmatch(r"/rest/api/2/issue/([A-Z]+-\d+)", path):
                issue = ISSUES.get(match[1])
                return self.reply(200 if issue else 404, issue or {"errorMessages": ["Issue Does Not Exist"]})
        return self.reply(404, {"error": {"message": "not found"}})

    do_GET = do_POST = do_PATCH = handle_request

    def log_message(self, fmt, *args):
        print(json.dumps({"service": "itsm-mock", "level": "INFO", "message": fmt % args}), flush=True)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()  # noqa: S104
