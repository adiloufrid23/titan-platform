"""Client ServiceNow (Table API) et Jira (REST v2), en bibliothèque standard."""

import base64
import json
import os
import urllib.parse
import urllib.request

URGENCY = {"critical": "1", "warning": "2"}


class ItsmClient:
    def __init__(self, url=None, user=None, password=None, jira_project="TITAN"):
        self.url = (url or os.environ["ITSM_URL"]).rstrip("/")
        self.jira_url = os.getenv("JIRA_URL", self.url).rstrip("/")
        credentials = f"{user or os.environ['ITSM_USER']}:{password or os.environ['ITSM_PASSWORD']}"
        self.auth = "Basic " + base64.b64encode(credentials.encode()).decode()
        self.jira_project = jira_project

    def _call(self, method: str, url: str, body: dict | None = None) -> dict:
        request = urllib.request.Request(  # noqa: S310 - URL fixée par la configuration
            url, json.dumps(body).encode() if body is not None else None, method=method,
            headers={"authorization": self.auth, "content-type": "application/json", "accept": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            return json.load(response)

    def find_open(self, correlation_id: str) -> dict | None:
        query = urllib.parse.urlencode({"sysparm_query": f"correlation_id={correlation_id}"})
        result = self._call("GET", f"{self.url}/api/now/table/incident?{query}")["result"]
        # États ServiceNow : 6 résolu, 7 clos, 8 annulé.
        return next((i for i in result if i["state"] not in ("6", "7", "8")), None)

    def open_incident(self, title: str, description: str, severity: str, correlation_id: str) -> dict:
        """Un seul incident ouvert par corrélation : une alerte répétée n'en crée pas un second."""
        existing = self.find_open(correlation_id)
        if existing:
            return existing
        level = URGENCY.get(severity, "3")
        return self._call("POST", f"{self.url}/api/now/table/incident", {
            "short_description": title[:160], "description": description, "urgency": level, "impact": level,
            "category": "software", "assignment_group": "PROD-ENGINEERING", "correlation_id": correlation_id})["result"]

    def resolve(self, sys_id: str, notes: str) -> dict:
        return self._call("PATCH", f"{self.url}/api/now/table/incident/{sys_id}", {
            "state": "6", "close_code": "Solved (Permanently)", "close_notes": notes})["result"]

    def create_problem_ticket(self, title: str, description: str, incident: str) -> str:
        return self._call("POST", f"{self.jira_url}/rest/api/2/issue", {"fields": {
            "project": {"key": self.jira_project}, "issuetype": {"name": "Task"},
            "summary": title[:250], "description": f"{description}\n\nIncident : {incident}",
            "labels": ["post-mortem", "production"]}})["key"]
