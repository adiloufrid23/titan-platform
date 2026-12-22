import asyncio
import json
import threading
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import pytest
from itsm.main import INCIDENTS, ISSUES, Handler
from titan_aiops import tools
from titan_aiops.agent import Auditor, investigate
from titan_aiops.bridge import process
from titan_aiops.itsm import ItsmClient
from titan_aiops.mcp_server import build_server
from titan_aiops.triage import diagnose


@pytest.fixture
def itsm(monkeypatch):
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    INCIDENTS.clear()
    ISSUES.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield ItsmClient(f"http://127.0.0.1:{server.server_port}", "titan", "titan-demo")
    server.shutdown()


def alert(status, name="PaymentsStuck", fingerprint="abc123"):
    return {"status": status, "labels": {"alertname": name, "severity": "critical", "service": "payment-processor"},
            "annotations": {"summary": "3 bloqués", "runbook": "RB-04"}, "fingerprint": fingerprint,
            "startsAt": "2026-01-01T00:00:00Z", "endsAt": "2026-01-01T00:05:00Z"}


def test_alert_lifecycle(itsm):
    assert process({"alerts": [alert("firing")]}, itsm) == ["open INC0000001"]
    process({"alerts": [alert("firing")]}, itsm)
    assert len(INCIDENTS) == 1  # répétition dédupliquée
    process({"alerts": [alert("firing", fingerprint="autre")]}, itsm)
    assert len(INCIDENTS) == 2
    assert process({"alerts": [alert("resolved")]}, itsm) == ["resolve INC0000001"]
    assert process({"alerts": [alert("resolved")]}, itsm) == []
    # Une rechute après résolution est un nouvel incident.
    assert process({"alerts": [alert("firing")]}, itsm) == ["open INC0000003"]


def test_jira_ticket(itsm):
    key = itsm.create_problem_ticket("Post-mortem", "Analyse", "INC0000001")
    assert key == "TITAN-1" and "INC0000001" in ISSUES[key]["fields"]["description"]


def test_mask_hides_ibans():
    masked = tools.mask("de FR7630001007941234567890185 vers DE89370400440532013000")
    assert masked == "de FR76****0185 vers DE89****3000"


@pytest.mark.parametrize("name", ["../../.env", "/etc/passwd", "RB-99"])
def test_runbook_traversal_is_refused(name):
    with pytest.raises(ValueError):
        tools.read_runbook(name)


def test_restart_is_limited_to_the_allow_list():
    with pytest.raises(ValueError, match="non autorisé"):
        tools.restart_service("postgres; rm -rf /", "test")


def test_mcp_publishes_write_tools_only_on_request():
    def names(write):
        return {t.name for t in asyncio.run(build_server(write).list_tools())}
    assert "search_logs" in names(False)
    assert not names(False) & {"restart_service", "create_incident"}
    assert "restart_service" in names(True)


def test_triage_finds_the_upstream_cause():
    alerts = [{"state": s, "labels": {"alertname": n, "service": "kafka"}, "annotations": {"runbook": "RB-03"}}
              for n, s in (("PaymentsStuck", "firing"), ("TargetDown", "firing"), ("ApiLatencyHigh", "pending"))]
    result = diagnose(alerts)
    assert (result["root_alert"], result["secondary"]) == ("TargetDown", ["PaymentsStuck"])
    assert diagnose([])["status"] == "OK"


class ScriptedClaude:
    """Remplace l'API : rejoue des réponses et garde les requêtes reçues."""

    def __init__(self, *turns):
        self.turns, self.requests = list(turns), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.requests.append({**request, "messages": list(request["messages"])})
        return self.turns.pop(0)


def use(name, **arguments):
    return SimpleNamespace(stop_reason="tool_use", content=[
        SimpleNamespace(type="tool_use", id="t1", name=name, input=arguments)])


END = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="Constat : ...")])


def run_agent(tmp_path, *turns, approve=lambda *_: False):
    calls = []

    def read_status() -> str:
        """Lit l'état."""
        return "sain"

    def restart(service: str) -> str:
        """Redémarre."""
        calls.append(service)
        return "fait"

    client, path = ScriptedClaude(*turns), tmp_path / "audit.jsonl"
    answer = investigate("Pourquoi ?", client, Auditor(path), approve, (read_status,), (restart,))
    last = client.requests[-1]["messages"][-1]["content"][0] if len(client.requests) > 1 else None
    return answer, calls, last, [json.loads(line) for line in path.read_text().splitlines()]


def test_agent_reads_without_asking(tmp_path):
    answer, _, result, _ = run_agent(tmp_path, use("read_status"), END)
    assert answer.startswith("Constat") and result["content"] == "sain" and not result["is_error"]


def test_agent_cannot_write_without_approval(tmp_path):
    _, calls, result, audit = run_agent(tmp_path, use("restart", service="payment-api"), END)
    assert calls == [] and result["is_error"] and "Refusé" in result["content"]
    assert next(e for e in audit if e["event"] == "tool")["approved"] is False


def test_agent_writes_once_approved(tmp_path):
    _, calls, _, _ = run_agent(tmp_path, use("restart", service="payment-api"), END, approve=lambda *_: True)
    assert calls == ["payment-api"]


def test_agent_survives_bad_tool_calls(tmp_path):
    _, _, result, _ = run_agent(tmp_path, use("inexistant"), END)
    assert result["is_error"]
    _, calls, result, _ = run_agent(tmp_path, use("restart", mauvais=1), END, approve=lambda *_: True)
    assert calls == [] and result["is_error"]


def test_agent_never_runs_truncated_calls(tmp_path):
    cut = use("restart", service="payment-api")
    cut.stop_reason = "max_tokens"
    with pytest.raises(RuntimeError, match="max_tokens"):
        run_agent(tmp_path, cut, approve=lambda *_: True)
