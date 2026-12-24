"""OfficeBridge MCP server: one interface over China's office platforms.

OfficeBridge is an aggregation layer. It connects to the *official*
MCP servers of Tencent Docs, Feishu/Lark, DingTalk and WeCom and
exposes one unified tool set, plus the cross-platform operations no
single official server provides: search everywhere at once, and copy
a document from one platform to another.

Configure downstream servers in officebridge.json (see
config.example.json); credentials are referenced by environment
variable name only.
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from .aggregator import OfficeAggregator
from .config import load_config


def create_server(aggregator: OfficeAggregator | None = None) -> FastMCP:
    agg = aggregator if aggregator is not None else OfficeAggregator(load_config())
    mcp = FastMCP(
        "officebridge",
        instructions=(
            "Unified access to Tencent Docs, Feishu, DingTalk and WeCom "
            "via their official MCP servers. Use office_providers first "
            "to see what is configured. office_search with provider='all' "
            "searches every configured platform at once. office_create "
            "and office_copy write real documents into the user's "
            "accounts — confirm title and target platform first."
        ),
    )

    @mcp.tool()
    async def office_providers() -> list[dict[str, Any]]:
        """List office platforms, whether each is configured, and which
        unified operations map to which official tools."""
        return agg.providers_status()

    @mcp.tool()
    async def office_search(
        keyword: str, provider: str = "all", limit: int = 20
    ) -> dict[str, Any]:
        """Search documents by keyword. provider is one of
        'tencent-docs', 'feishu', 'dingtalk', 'wecom', or 'all' to
        search every configured platform concurrently and merge the
        results (each tagged with its source platform)."""
        return await agg.search(keyword, provider=provider, limit=limit)

    @mcp.tool()
    async def office_read(file_id: str, provider: str) -> dict[str, Any]:
        """Read a document's content from the given platform."""
        return await agg.read(file_id, provider=provider)

    @mcp.tool()
    async def office_list(provider: str, folder_id: str = "") -> dict[str, Any]:
        """List files / space nodes on the given platform."""
        return await agg.list_files(provider=provider, folder_id=folder_id)

    @mcp.tool()
    async def office_create(
        title: str, provider: str, content: str = "", folder_id: str = ""
    ) -> dict[str, Any]:
        """Create a document on the given platform. WARNING: this really
        creates a document in the user's account. Confirm the title,
        content and target platform with the user first."""
        return await agg.create(
            title, provider=provider, content=content, folder_id=folder_id
        )

    @mcp.tool()
    async def office_copy(
        file_id: str,
        source_provider: str,
        target_provider: str,
        title: str = "",
    ) -> dict[str, Any]:
        """Copy a document across platforms: read it from
        source_provider and create it on target_provider. WARNING:
        this really creates a new document in the target account.
        Fidelity depends on what the source read tool returns."""
        return await agg.copy(
            file_id=file_id,
            source_provider=source_provider,
            target_provider=target_provider,
            title=title,
        )

    return mcp


def main() -> None:
    create_server().run()


if __name__ == "__main__":
    main()
