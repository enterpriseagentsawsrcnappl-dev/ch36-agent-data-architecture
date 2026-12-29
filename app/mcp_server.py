"""MCP server exposing the data-layer tools (Model Context Protocol, official Python SDK / FastMCP).

Run over stdio for an MCP client:  python -m app.mcp_server
Each tool takes `role`, which the host passes after its own check; `authorize` still applies.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from mcp.server.fastmcp import FastMCP

from app import tools as data_tools
from app.agent import LineageAssistant
from app.config import get_settings
from app.seed import seed
from app.store import Store, build_store

mcp = FastMCP("agent-data-architecture")
_store: Store | None = None


def bind(store: Store) -> None:
    global _store
    _store = store


def _s() -> Store:
    global _store
    if _store is None:
        store = build_store(get_settings().database_url)
        seed(store)
        bind(store)
    assert _store is not None
    return _store


@mcp.tool(name="catalogue.search")
def catalogue_search(role: str, query: str = "") -> list[dict[str, Any]]:
    """Search catalogue entries by field name or description. Requires the catalogue permission."""
    return data_tools.search_catalogue(_s(), role, query)


@mcp.tool(name="lineage.trace")
def lineage_trace(role: str, context_id: str) -> dict[str, Any] | None:
    """Lineage path for a context record. Requires the lineage permission."""
    return data_tools.trace_lineage(_s(), role, context_id)


@mcp.tool(name="lineage.ask")
def lineage_ask(role: str, question: str) -> dict[str, Any]:
    """Answer where a catalogue field comes from. Returns paths and citations, never values."""
    result = LineageAssistant(_s()).answer(role, question)
    return {"answer": result.answer, "citations": result.citations, "path": result.path, "handoff": result.handoff}


@mcp.tool(name="context.read")
def context_read(role: str, subject_id: str | None = None) -> list[dict[str, Any]]:
    """Context records for a subject, restricted columns masked by role."""
    return data_tools.read_context(_s(), role, subject_id)


@mcp.tool(name="pipeline.run")
def pipeline_run(role: str) -> dict[str, Any]:
    """Run ingestion over approved sources. Requires the run_pipeline permission."""
    return data_tools.run_pipeline(_s(), role, datetime.now(timezone.utc))


if __name__ == "__main__":
    mcp.run()
