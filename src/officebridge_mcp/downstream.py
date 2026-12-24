"""Downstream MCP client: connects to official platform MCP servers.

Each call opens a short-lived client session (stdio subprocess or
streamable HTTP) using the official ``mcp`` Python SDK, initializes it,
calls one tool, and normalizes the result to plain Python data
(structured content if present, else JSON-parsed text, else raw text).
"""

from __future__ import annotations

import json
import os
from typing import Any, Protocol

from .config import ProviderConfig, resolve_env_refs
from .errors import OfficeError


class DownstreamClient(Protocol):
    """Anything that can call a tool on one downstream MCP server."""

    async def call_tool(self, tool: str, arguments: dict[str, Any]) -> Any:
        ...

    async def list_tools(self) -> list[str]:
        ...


def _normalize_result(result: Any) -> Any:
    structured = getattr(result, "structuredContent", None)
    if structured is not None:
        return structured
    texts = [
        getattr(block, "text", "")
        for block in getattr(result, "content", []) or []
        if getattr(block, "text", "")
    ]
    if not texts:
        return None
    joined = "\n".join(texts)
    try:
        return json.loads(joined)
    except ValueError:
        return joined


class McpDownstreamClient:
    """Real downstream client backed by the official mcp SDK."""

    def __init__(self, config: ProviderConfig):
        self._config = config

    async def _session(self):
        """Async context manager yielding an initialized ClientSession."""
        from contextlib import asynccontextmanager

        cfg = self._config

        @asynccontextmanager
        async def _connect():
            from mcp import ClientSession

            if cfg.transport == "stdio":
                from mcp import StdioServerParameters
                from mcp.client.stdio import stdio_client

                env = dict(os.environ)
                for key, value in cfg.env.items():
                    env[key] = resolve_env_refs(value, provider=cfg.name)
                params = StdioServerParameters(
                    command=resolve_env_refs(cfg.command, provider=cfg.name),
                    args=[
                        resolve_env_refs(arg, provider=cfg.name) for arg in cfg.args
                    ],
                    env=env,
                )
                async with stdio_client(params) as (read, write):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        yield session
            elif cfg.transport == "streamable-http":
                from mcp.client.streamable_http import streamablehttp_client

                headers = {
                    key: resolve_env_refs(value, provider=cfg.name)
                    for key, value in cfg.headers.items()
                }
                url = resolve_env_refs(cfg.url, provider=cfg.name)
                async with streamablehttp_client(url, headers=headers) as (
                    read,
                    write,
                    _get_session_id,
                ):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        yield session
            else:
                raise OfficeError(
                    f"Provider {cfg.name!r} has unsupported transport "
                    f"{cfg.transport!r}. Use 'stdio' or 'streamable-http'.",
                    provider=cfg.name,
                )

        return _connect()

    async def call_tool(self, tool: str, arguments: dict[str, Any]) -> Any:
        try:
            async with await self._session() as session:
                result = await session.call_tool(tool, arguments)
        except OfficeError:
            raise
        except Exception as exc:  # connection / protocol failures
            raise OfficeError(
                f"Could not call {tool!r} on the official "
                f"{self._config.name} MCP server: {exc}",
                provider=self._config.name,
            ) from exc
        if getattr(result, "isError", False):
            detail = _normalize_result(result)
            raise OfficeError(
                f"Official {self._config.name} MCP tool {tool!r} "
                f"returned an error: {detail}",
                provider=self._config.name,
            )
        return _normalize_result(result)

    async def list_tools(self) -> list[str]:
        try:
            async with await self._session() as session:
                result = await session.list_tools()
        except OfficeError:
            raise
        except Exception as exc:
            raise OfficeError(
                f"Could not list tools on the official "
                f"{self._config.name} MCP server: {exc}",
                provider=self._config.name,
            ) from exc
        return [tool.name for tool in result.tools]


def default_client_factory(config: ProviderConfig) -> DownstreamClient:
    return McpDownstreamClient(config)
