"""Le serveur MCP, lancé comme le ferait un vrai client (stdio), contre la plateforme démarrée."""

import asyncio
import os
import sys

from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from test_platform import ALPHA, BETA, ROOT, call, payment, wait_final


def test_mcp_investigation(postgres_port):
    payment_id = call("POST", "/v1/payments", payment(ALPHA, BETA, 11))[1]["id"]
    wait_final(payment_id)
    env = {"PATH": os.environ["PATH"], "PYTHONPATH": str(ROOT / "aiops"), "no_proxy": "*",
           "PROMETHEUS_URL": "http://127.0.0.1:9090", "OPENSEARCH_URL": "http://127.0.0.1:9200",
           "READONLY_DATABASE_URL": postgres_port}

    async def scenario():
        params = StdioServerParameters(command=sys.executable, args=["-m", "titan_aiops.mcp_server"], env=env)
        async with Client(stdio_client(params)) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            assert "restart_service" not in names
            out = {}
            for tool, args in (("get_payment", {"payment_id": payment_id}), ("get_payment_health", {}),
                               ("get_active_alerts", {}), ("query_metrics", {"promql": "up"}),
                               ("get_database_locks", {})):
                result = await client.call_tool(tool, args)
                assert not result.is_error, result.content
                out[tool] = result.content[0].text
            return out

    out = asyncio.run(scenario())
    assert "FR76****0185" in out["get_payment"] and ALPHA not in out["get_payment"]
    assert '"ledger_imbalances": 0' in out["get_payment_health"]
    assert '"series": 4' in out["query_metrics"]
