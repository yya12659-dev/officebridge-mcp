"""The aggregation core: one interface over the official MCP servers.

Unified operations (search / read / create / list) are dispatched to a
platform's official MCP server through mappings.py. Two operations are
genuinely new — no single platform's official server does them:

- cross-platform search (``provider="all"``): fan out concurrently,
  merge, and tag every result with its source platform;
- cross-platform copy (``office_copy``): read on one platform, create
  on another.
"""

from __future__ import annotations

import asyncio
from typing import Any, Callable

from .config import KNOWN_PROVIDERS, OfficeConfig, ProviderConfig
from .downstream import DownstreamClient, default_client_factory
from .errors import OfficeError
from .mappings import DISPLAY_NAMES, get_mapping

ClientFactory = Callable[[ProviderConfig], DownstreamClient]


class OfficeAggregator:
    def __init__(
        self,
        config: OfficeConfig,
        *,
        client_factory: ClientFactory | None = None,
    ):
        self._config = config
        self._client_factory = client_factory or default_client_factory

    # -- status -----------------------------------------------------------

    def providers_status(self) -> list[dict[str, Any]]:
        status: list[dict[str, Any]] = []
        for name in KNOWN_PROVIDERS:
            cfg = self._config.provider(name)
            entry: dict[str, Any] = {
                "provider": name,
                "display_name": DISPLAY_NAMES.get(name, name),
                "configured": bool(cfg and cfg.configured),
                "enabled": bool(cfg and cfg.enabled),
                "transport": cfg.transport if cfg else "",
                "operations": {},
            }
            for operation in ("search", "read", "create", "list"):
                mapping = get_mapping(
                    name, operation, cfg.tool_overrides if cfg else None
                )
                entry["operations"][operation] = (
                    {
                        "tool": mapping.tool,
                        "verified": mapping.verified,
                        "notes": mapping.notes,
                    }
                    if mapping is not None
                    else {"tool": None, "verified": False,
                          "notes": "No verified official document tool; "
                                   "see README."}
                )
            status.append(entry)
        # Surface unknown providers from config too, so typos are visible.
        for name, cfg in self._config.providers.items():
            if name not in KNOWN_PROVIDERS:
                status.append(
                    {
                        "provider": name,
                        "display_name": name,
                        "configured": cfg.configured,
                        "enabled": cfg.enabled,
                        "transport": cfg.transport,
                        "operations": {},
                        "warning": "Unknown provider id; no built-in mappings.",
                    }
                )
        return status

    # -- dispatch -----------------------------------------------------------

    def _require_configured(self, provider: str) -> ProviderConfig:
        cfg = self._config.provider(provider)
        if cfg is None or not cfg.configured:
            raise OfficeError(
                f"Provider {provider!r} is not configured. Add it to the "
                "OfficeBridge config file (see config.example.json and "
                "the README) and set its credential environment variables.",
                provider=provider,
            )
        return cfg

    async def _call(
        self, provider: str, operation: str, unified_args: dict[str, Any]
    ) -> Any:
        cfg = self._require_configured(provider)
        if cfg.transport == "direct":
            return await self._call_direct(provider, operation, unified_args)
        mapping = get_mapping(provider, operation, cfg.tool_overrides)
        if mapping is None:
            raise OfficeError(
                f"Operation {operation!r} is not available for "
                f"{DISPLAY_NAMES.get(provider, provider)}: no verified "
                "official document tool was found (checked 2026-12-23). "
                "If your server's tools/list shows one, wire it up via "
                "tool_overrides in the config file.",
                provider=provider,
            )
        client = self._client_factory(cfg)
        return await client.call_tool(mapping.tool, mapping.build_args(unified_args))

    async def _call_direct(
        self, provider: str, operation: str, unified_args: dict[str, Any]
    ) -> Any:
        """Optional direct-API mode (currently Tencent Docs only).

        The aggregation mode over official MCP servers is the default
        and recommended path; direct mode exists for users who already
        have open-platform OAuth credentials.
        """
        if provider != "tencent-docs":
            raise OfficeError(
                f"Direct mode is only implemented for tencent-docs, not {provider!r}.",
                provider=provider,
            )
        from .providers.tencent_docs import TencentDocsProvider

        direct = TencentDocsProvider()
        if operation == "search":
            files = await direct.search(
                unified_args.get("keyword", ""),
                limit=int(unified_args.get("limit", 20)),
            )
            return [f.to_dict() for f in files]
        if operation == "read":
            return (await direct.read(unified_args["file_id"])).to_dict()
        if operation == "create":
            created = await direct.create(
                unified_args.get("title", "Untitled"),
                doc_type=unified_args.get("doc_type", "doc"),
                folder_id=unified_args.get("folder_id", "/"),
            )
            return created.to_dict()
        if operation == "list":
            files = await direct.list_folder(unified_args.get("folder_id", "/"))
            return [f.to_dict() for f in files]
        raise OfficeError(f"Unknown operation {operation!r}.", provider=provider)

    # -- unified operations -------------------------------------------------

    async def search(
        self, keyword: str, *, provider: str = "all", limit: int = 20
    ) -> dict[str, Any]:
        """Search one platform, or all configured platforms concurrently."""
        if provider != "all":
            result = await self._call(
                provider, "search", {"keyword": keyword, "limit": limit}
            )
            return {"provider": provider, "results": _tag_results(result, provider)}

        configured = self._config.enabled_providers()
        if not configured:
            raise OfficeError(
                "No office platform is configured. Copy config.example.json "
                "to officebridge.json, enable at least one provider, and "
                "set its credential environment variables. See the README."
            )

        async def _one(cfg: ProviderConfig) -> tuple[str, Any, str]:
            try:
                result = await self._call(
                    cfg.name, "search", {"keyword": keyword, "limit": limit}
                )
                return cfg.name, _tag_results(result, cfg.name), ""
            except OfficeError as exc:
                return cfg.name, None, str(exc)

        outcomes = await asyncio.gather(*(_one(cfg) for cfg in configured))
        merged: list[Any] = []
        errors: dict[str, str] = {}
        for name, results, error in outcomes:
            if error:
                errors[name] = error
            elif isinstance(results, list):
                merged.extend(results)
            elif results is not None:
                merged.append(results)
        return {"provider": "all", "results": merged, "errors": errors}

    async def read(self, file_id: str, *, provider: str) -> dict[str, Any]:
        result = await self._call(provider, "read", {"file_id": file_id})
        return {"provider": provider, "file_id": file_id, "content": result}

    async def create(
        self,
        title: str,
        *,
        provider: str,
        content: str = "",
        folder_id: str = "",
    ) -> dict[str, Any]:
        result = await self._call(
            provider,
            "create",
            {"title": title, "content": content, "folder_id": folder_id},
        )
        return {"provider": provider, "created": result}

    async def list_files(
        self, *, provider: str, folder_id: str = ""
    ) -> dict[str, Any]:
        result = await self._call(provider, "list", {"folder_id": folder_id})
        return {"provider": provider, "results": _tag_results(result, provider)}

    async def copy(
        self,
        *,
        file_id: str,
        source_provider: str,
        target_provider: str,
        title: str = "",
    ) -> dict[str, Any]:
        """Read a document on one platform and create it on another.

        WARNING: this really creates a new document in the target
        platform account. Content fidelity depends on what the source
        platform's read tool returns (usually plain text / markdown).
        """
        if source_provider == target_provider:
            raise OfficeError(
                "office_copy needs two different providers; got "
                f"{source_provider!r} for both source and target."
            )
        source = await self.read(file_id, provider=source_provider)
        content = _content_to_text(source.get("content"))
        created = await self.create(
            title or f"Copy of {file_id}",
            provider=target_provider,
            content=content,
        )
        return {
            "source_provider": source_provider,
            "target_provider": target_provider,
            "source_file_id": file_id,
            "created": created.get("created"),
        }


def _tag_results(result: Any, provider: str) -> Any:
    """Tag list items with their source platform; pass scalars through."""
    if isinstance(result, list):
        tagged = []
        for item in result:
            if isinstance(item, dict):
                tagged.append({**item, "provider": provider})
            else:
                tagged.append({"provider": provider, "value": item})
        return tagged
    if isinstance(result, dict):
        for key in ("items", "list", "results", "files"):
            if isinstance(result.get(key), list):
                return {**result, key: _tag_results(result[key], provider),
                        "provider": provider}
        return {**result, "provider": provider}
    return result


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        for key in ("content", "text", "markdown", "raw_content"):
            if isinstance(content.get(key), str):
                return content[key]
    return "" if content is None else str(content)
