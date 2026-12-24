# Changelog

## 0.2.0 — 2026-12-23

Repositioned as an aggregation layer over the platforms' official MCP
servers (all four platforms ship one; reimplementing their APIs adds no
value).

- MCP aggregation client (official `mcp` SDK): stdio and streamable
  HTTP transports, JSON config file, credentials referenced by
  environment-variable name only.
- Unified tools: `office_providers`, `office_search` (single platform
  or `provider="all"` cross-platform fan-out with source tagging),
  `office_read`, `office_list`, `office_create`, `office_copy`
  (cross-platform document copy).
- Tool-name mappings isolated in `mappings.py`, with per-user
  `tool_overrides` in config. Tencent Docs and Feishu mappings use
  documented official tool names; DingTalk document operations are
  marked unsupported (no official document profile found); WeCom
  mappings are placeholders pending runtime `tools/list` discovery.
- The 0.1.0 Tencent Docs REST adapter remains as an optional
  `"transport": "direct"` mode.
- Removed `office_metadata` / `office_usage` tools (not part of the
  unified aggregation surface).

## 0.1.0 — 2026-12-23

First release.

- Unified office interface (`OfficeProvider`) with one data model and
  plain-language errors across platforms.
- Tencent Docs adapter: keyword search, folder listing, file metadata,
  document reading, document creation, API usage.
- MCP tools: `office_search`, `office_list`, `office_metadata`,
  `office_read`, `office_create`, `office_usage`, each taking a `provider`
  argument (default `tencent-docs`).
- Feishu, DingTalk and WeCom are declared as planned providers and return a
  clear "not implemented yet" error.
