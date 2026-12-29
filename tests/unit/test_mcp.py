import asyncio

import pytest

from app import mcp_server


@pytest.fixture(autouse=True)
def bound(ingested):
    mcp_server.bind(ingested)


def test_mcp_server_exposes_the_four_data_tools():
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert names == {"catalogue.search", "lineage.trace", "lineage.ask", "context.read", "pipeline.run"}


def test_mcp_lineage_ask_returns_citation():
    result = asyncio.run(mcp_server.mcp.call_tool("lineage.ask", {"role": "agent-developer", "question": "claim amount"}))
    assert "CAT-CLAIM-AMOUNT" in str(result)


def test_mcp_pipeline_run_denied_for_developer():
    with pytest.raises(Exception, match="may not run_pipeline"):
        asyncio.run(mcp_server.mcp.call_tool("pipeline.run", {"role": "agent-developer"}))
