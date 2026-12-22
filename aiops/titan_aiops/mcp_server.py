"""Serveur MCP (stdio) : branche n'importe quel client MCP sur la production TITAN.

Les outils d'écriture ne sont publiés que si MCP_ENABLE_WRITE=1."""

import os

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from .tools import READ_TOOLS, RUNBOOKS, WRITE_TOOLS


def build_server(write: bool = False) -> MCPServer:
    server = MCPServer("titan-ops", version="1.0.0", instructions=(
        "Diagnostic de la plateforme de paiements TITAN. Commencer par get_active_alerts, "
        "puis lire le runbook indiqué avant de conclure."))
    for func in READ_TOOLS:
        server.add_tool(func, annotations=ToolAnnotations(read_only_hint=True))
    if write:
        for func in WRITE_TOOLS:
            server.add_tool(func, annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True))

    @server.resource("runbook://{name}")
    def runbook(name: str) -> str:
        """Procédure d'exploitation au format Markdown."""
        for path in RUNBOOKS.glob("RB-*.md"):
            if path.stem == name:
                return path.read_text(encoding="utf-8")
        raise ValueError("runbook inconnu")

    return server


if __name__ == "__main__":
    build_server(os.getenv("MCP_ENABLE_WRITE") == "1").run("stdio")
