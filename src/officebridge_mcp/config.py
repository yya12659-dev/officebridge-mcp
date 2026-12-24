"""Configuration loading for the aggregation layer.

OfficeBridge connects to each platform's *official* MCP server. Which
servers to connect to, and how, is described by a JSON config file:

    {
      "providers": {
        "tencent-docs": {
          "enabled": true,
          "transport": "streamable-http",
          "url": "https://docs.qq.com/openapi/mcp",
          "headers": {"Authorization": "${TENCENT_DOCS_TOKEN}"}
        },
        "feishu": {
          "enabled": true,
          "transport": "stdio",
          "command": "npx",
          "args": ["-y", "@larksuiteoapi/lark-mcp", "mcp",
                   "-a", "${FEISHU_APP_ID}", "-s", "${FEISHU_APP_SECRET}"]
        }
      }
    }

Credentials are only ever *referenced* by environment-variable name
(``${NAME}``); literal secrets in the config file are discouraged and
never required. Resolution happens at connect time so a missing variable
produces a clear error naming the variable, not a silent failure.

Config discovery order: ``$OFFICEBRIDGE_CONFIG``, then
``./officebridge.json``, then ``~/.config/officebridge/config.json``.
If none exists, every provider is reported as not configured.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import OfficeError

ENV_CONFIG_PATH = "OFFICEBRIDGE_CONFIG"

#: Platforms OfficeBridge knows how to aggregate. ``dingtalk`` and
#: ``wecom`` are included for configuration/status purposes; see
#: mappings.py for what is verified about their document tools.
KNOWN_PROVIDERS = ("tencent-docs", "feishu", "dingtalk", "wecom")

_ENV_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


@dataclass
class ProviderConfig:
    """One downstream official MCP server."""

    name: str
    enabled: bool = False
    transport: str = ""  # "stdio" | "streamable-http" | "direct"
    command: str = ""
    args: list[str] = field(default_factory=list)
    url: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    env: dict[str, str] = field(default_factory=dict)
    #: Optional per-provider tool-name overrides:
    #: {"search": "my_search_tool", ...} — wins over mappings.py.
    tool_overrides: dict[str, str] = field(default_factory=dict)

    @property
    def configured(self) -> bool:
        if not self.enabled:
            return False
        if self.transport == "stdio":
            return bool(self.command)
        if self.transport == "streamable-http":
            return bool(self.url)
        if self.transport == "direct":
            return True
        return False


@dataclass
class OfficeConfig:
    providers: dict[str, ProviderConfig] = field(default_factory=dict)
    source_path: str = ""

    def provider(self, name: str) -> ProviderConfig | None:
        return self.providers.get(name)

    def enabled_providers(self) -> list[ProviderConfig]:
        return [p for p in self.providers.values() if p.configured]


def resolve_env_refs(value: str, *, provider: str = "") -> str:
    """Expand ``${NAME}`` references from the process environment.

    Raises OfficeError naming every missing variable.
    """
    missing: list[str] = []

    def repl(match: re.Match[str]) -> str:
        name = match.group(1)
        resolved = os.environ.get(name)
        if resolved is None:
            missing.append(name)
            return match.group(0)
        return resolved

    out = _ENV_REF.sub(repl, value)
    if missing:
        raise OfficeError(
            "Missing credential environment variable(s): "
            + ", ".join(sorted(set(missing)))
            + ". Set them in the MCP server environment; never paste "
            "secrets into the config file. See the README.",
            provider=provider,
        )
    return out


def _parse_provider(name: str, raw: Any) -> ProviderConfig:
    if not isinstance(raw, dict):
        raise OfficeError(f"Config for provider {name!r} must be a JSON object.")
    return ProviderConfig(
        name=name,
        enabled=bool(raw.get("enabled", False)),
        transport=str(raw.get("transport", "")),
        command=str(raw.get("command", "")),
        args=[str(a) for a in raw.get("args", [])],
        url=str(raw.get("url", "")),
        headers={str(k): str(v) for k, v in (raw.get("headers") or {}).items()},
        env={str(k): str(v) for k, v in (raw.get("env") or {}).items()},
        tool_overrides={
            str(k): str(v) for k, v in (raw.get("tool_overrides") or {}).items()
        },
    )


def parse_config(data: Any, *, source_path: str = "") -> OfficeConfig:
    if not isinstance(data, dict):
        raise OfficeError("OfficeBridge config must be a JSON object.")
    raw_providers = data.get("providers") or {}
    if not isinstance(raw_providers, dict):
        raise OfficeError('OfficeBridge config "providers" must be a JSON object.')
    providers = {
        str(name): _parse_provider(str(name), raw)
        for name, raw in raw_providers.items()
    }
    return OfficeConfig(providers=providers, source_path=source_path)


def find_config_path(explicit: str | None = None) -> Path | None:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    env_path = os.environ.get(ENV_CONFIG_PATH)
    if env_path:
        candidates.append(Path(env_path).expanduser())
    candidates.append(Path.cwd() / "officebridge.json")
    candidates.append(Path.home() / ".config" / "officebridge" / "config.json")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def load_config(path: str | None = None) -> OfficeConfig:
    """Load config from disk; empty config when no file exists."""
    found = find_config_path(path)
    if found is None:
        if path or os.environ.get(ENV_CONFIG_PATH):
            raise OfficeError(
                "OfficeBridge config file not found: "
                + (path or os.environ.get(ENV_CONFIG_PATH, ""))
            )
        return OfficeConfig()
    try:
        data = json.loads(found.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise OfficeError(f"Could not read OfficeBridge config {found}: {exc}") from exc
    return parse_config(data, source_path=str(found))
