from mcp.shared.memory import create_connected_server_and_client_session

from officebridge_mcp.aggregator import OfficeAggregator
from officebridge_mcp.config import parse_config
from officebridge_mcp.server import create_server
from tests.test_aggregator import FakeDownstream


def make_server():
    calls = []
    config = parse_config(
        {"providers": {"tencent-docs": {
            "enabled": True, "transport": "streamable-http",
            "url": "https://docs.qq.com/openapi/mcp",
        }}}
    )
    agg = OfficeAggregator(
        config, client_factory=lambda cfg: FakeDownstream(cfg.name, calls)
    )
    return create_server(agg)


async def test_mcp_tools_listed_and_callable():
    server = make_server()
    async with create_connected_server_and_client_session(server._mcp_server) as client:
        tools = await client.list_tools()
        names = {t.name for t in tools.tools}
        assert names == {
            "office_providers", "office_search", "office_read",
            "office_list", "office_create", "office_copy",
        }
        result = await client.call_tool(
            "office_search", {"keyword": "周报", "provider": "tencent-docs"}
        )
        assert not result.isError
        text = "".join(getattr(c, "text", "") for c in result.content)
        assert "周报" in text
        result = await client.call_tool("office_providers", {})
        assert not result.isError
