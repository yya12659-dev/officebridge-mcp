import os

import pytest

from officebridge_mcp.aggregator import OfficeAggregator
from officebridge_mcp.config import parse_config, resolve_env_refs
from officebridge_mcp.errors import OfficeError


class FakeDownstream:
    """Mock downstream official MCP server, keyed by provider name."""

    def __init__(self, provider, calls):
        self.provider = provider
        self.calls = calls

    async def call_tool(self, tool, arguments):
        self.calls.append((self.provider, tool, arguments))
        if tool in ("search_space_file", "docx_builtin_search"):
            return [{"id": f"{self.provider}-1", "title": "周报"}]
        if tool in ("get_content", "docx_v1_document_raw_content"):
            return {"content": "# 周报\n本周进展"}
        if tool in ("create_smartcanvas_by_markdown", "docx_v1_document_create"):
            return {"id": f"{self.provider}-new", "title": arguments.get("title")}
        if tool in ("query_space_node", "drive_v1_file_list"):
            return [{"id": "f1", "title": "文件夹"}]
        raise AssertionError(f"unexpected downstream tool {tool}")

    async def list_tools(self):
        return ["search_space_file", "get_content"]


def make_aggregator():
    calls = []
    config = parse_config(
        {
            "providers": {
                "tencent-docs": {
                    "enabled": True,
                    "transport": "streamable-http",
                    "url": "https://docs.qq.com/openapi/mcp",
                    "headers": {"Authorization": "${TENCENT_DOCS_TOKEN}"},
                },
                "feishu": {
                    "enabled": True,
                    "transport": "stdio",
                    "command": "npx",
                    "args": ["-y", "@larksuiteoapi/lark-mcp", "mcp"],
                },
                "dingtalk": {"enabled": False, "transport": "stdio", "command": "npx"},
            }
        }
    )
    agg = OfficeAggregator(
        config, client_factory=lambda cfg: FakeDownstream(cfg.name, calls)
    )
    return agg, calls


def test_config_loading_and_status():
    agg, _ = make_aggregator()
    status = {s["provider"]: s for s in agg.providers_status()}
    assert status["tencent-docs"]["configured"] is True
    assert status["feishu"]["configured"] is True
    assert status["dingtalk"]["configured"] is False
    assert status["wecom"]["configured"] is False
    assert status["tencent-docs"]["operations"]["search"]["tool"] == "search_space_file"
    assert status["dingtalk"]["operations"]["search"]["tool"] is None


def test_env_ref_resolution_and_missing_credential(monkeypatch):
    monkeypatch.setenv("SOME_TOKEN", "secret-value")
    assert resolve_env_refs("Bearer ${SOME_TOKEN}") == "Bearer secret-value"
    monkeypatch.delenv("SOME_TOKEN")
    with pytest.raises(OfficeError, match="SOME_TOKEN"):
        resolve_env_refs("${SOME_TOKEN}")


async def test_mapping_dispatch_search():
    agg, calls = make_aggregator()
    result = await agg.search("周报", provider="feishu")
    assert calls == [("feishu", "docx_builtin_search", {"search_key": "周报"})]
    assert result["results"][0]["provider"] == "feishu"


async def test_cross_platform_search_merges_and_tags():
    agg, calls = make_aggregator()
    result = await agg.search("周报", provider="all")
    providers = {item["provider"] for item in result["results"]}
    assert providers == {"tencent-docs", "feishu"}
    assert result["errors"] == {}
    assert {c[1] for c in calls} == {"search_space_file", "docx_builtin_search"}


async def test_unconfigured_provider_clear_error():
    agg, _ = make_aggregator()
    with pytest.raises(OfficeError, match="not configured"):
        await agg.search("周报", provider="wecom")


async def test_unsupported_operation_clear_error():
    config = parse_config(
        {"providers": {"dingtalk": {"enabled": True, "transport": "stdio",
                                     "command": "npx"}}}
    )
    agg = OfficeAggregator(config, client_factory=lambda cfg: FakeDownstream(cfg.name, []))
    with pytest.raises(OfficeError, match="not available"):
        await agg.search("周报", provider="dingtalk")


async def test_copy_flow_reads_source_creates_target():
    agg, calls = make_aggregator()
    result = await agg.copy(
        file_id="tencent-docs-1",
        source_provider="tencent-docs",
        target_provider="feishu",
        title="周报（副本）",
    )
    assert ("tencent-docs", "get_content", {"file_id": "tencent-docs-1"}) in calls
    create_calls = [c for c in calls if c[1] == "docx_v1_document_create"]
    assert create_calls and create_calls[0][0] == "feishu"
    assert result["created"]["id"] == "feishu-new"


async def test_copy_same_provider_rejected():
    agg, _ = make_aggregator()
    with pytest.raises(OfficeError, match="two different providers"):
        await agg.copy(file_id="1", source_provider="feishu", target_provider="feishu")


async def test_tool_overrides_win():
    calls = []
    config = parse_config(
        {"providers": {"wecom": {
            "enabled": True, "transport": "streamable-http",
            "url": "https://example.invalid/mcp",
            "tool_overrides": {"search": "my_wecom_search"},
        }}}
    )

    class Fake(FakeDownstream):
        async def call_tool(self, tool, arguments):
            self.calls.append((self.provider, tool, arguments))
            return [{"id": "w1", "title": "周报"}]

    agg = OfficeAggregator(config, client_factory=lambda cfg: Fake(cfg.name, calls))
    result = await agg.search("周报", provider="wecom")
    assert calls[0][1] == "my_wecom_search"
    assert result["results"][0]["provider"] == "wecom"
