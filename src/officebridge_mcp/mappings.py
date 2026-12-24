"""Tool-name mappings: unified semantics -> official MCP tool names.

This file is the maintenance surface of OfficeBridge. When a platform
renames a tool in its official MCP server, the fix is a one-line change
here (or a ``tool_overrides`` entry in the user's config) — no other
code changes.

Verification status (checked 2026-12-23 against official docs):

- tencent-docs: official hosted MCP at https://docs.qq.com/openapi/mcp,
  personal token in the ``Authorization`` header. Tool names
  search_space_file / get_content / query_space_node /
  create_smartcanvas_by_markdown are documented; exact argument names
  should be confirmed against the live ``tools/list``.
- feishu: official @larksuiteoapi/lark-mcp (stdio). Tool names are
  snake_case by default (``--tool-name-case`` can change this):
  docx_builtin_search, docx_v1_document_raw_content,
  drive_v1_file_list, docx_v1_document_create.
- dingtalk: official dingtalk-mcp covers contacts, calendar, todos and
  bots. No document search/read profile was found in official docs, so
  document operations are marked unsupported rather than guessed.
- wecom: official MCP URL is issued per API-mode smart robot after
  authorization; Tencent does not publish a fixed tool-name list, so
  mappings are placeholders to be filled from runtime ``tools/list``
  discovery (or config ``tool_overrides``). Read capabilities need
  admin approval by default and document permission grants expire
  after 7 days.

``arg_map`` translates unified argument names to downstream argument
names. Argument names marked in ``notes`` as unverified may need
adjustment against the live server; that is expected maintenance.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ToolMapping:
    """How one unified operation maps to one downstream tool."""

    tool: str
    arg_map: dict[str, str] = field(default_factory=dict)
    extra_args: dict[str, Any] = field(default_factory=dict)
    verified: bool = False
    notes: str = ""

    def build_args(self, unified: dict[str, Any]) -> dict[str, Any]:
        args = dict(self.extra_args)
        for unified_name, downstream_name in self.arg_map.items():
            if unified_name in unified and unified[unified_name] is not None:
                args[downstream_name] = unified[unified_name]
        return args


#: Semantic operations every provider mapping may define.
OPERATIONS = ("search", "read", "create", "list")

MAPPINGS: dict[str, dict[str, ToolMapping | None]] = {
    "tencent-docs": {
        "search": ToolMapping(
            tool="search_space_file",
            arg_map={"keyword": "keyword"},
            verified=True,
            notes="Tool name documented; argument name unverified, confirm via tools/list.",
        ),
        "read": ToolMapping(
            tool="get_content",
            arg_map={"file_id": "file_id"},
            verified=True,
            notes="Tool name documented; argument name unverified, confirm via tools/list.",
        ),
        "create": ToolMapping(
            tool="create_smartcanvas_by_markdown",
            arg_map={"title": "title", "content": "content"},
            verified=True,
            notes="Official preferred creation tool; argument names unverified.",
        ),
        "list": ToolMapping(
            tool="query_space_node",
            arg_map={"folder_id": "node_id"},
            verified=True,
            notes="Lists knowledge-space nodes; argument name unverified.",
        ),
    },
    "feishu": {
        "search": ToolMapping(
            tool="docx_builtin_search",
            arg_map={"keyword": "search_key"},
            verified=True,
            notes="Snake-case name; depends on --tool-name-case and enabled presets.",
        ),
        "read": ToolMapping(
            tool="docx_v1_document_raw_content",
            arg_map={"file_id": "document_id"},
            verified=True,
            notes="Returns raw document text.",
        ),
        "create": ToolMapping(
            tool="docx_v1_document_create",
            arg_map={"title": "title", "folder_id": "folder_token"},
            verified=True,
            notes="Creates a blank docx; content must be appended via other tools.",
        ),
        "list": ToolMapping(
            tool="drive_v1_file_list",
            arg_map={"folder_id": "folder_token"},
            verified=True,
            notes="Drive file listing.",
        ),
    },
    "dingtalk": {
        # Official dingtalk-mcp profiles cover contacts/calendar/todos/
        # bots; no document search/read/create tool was found in the
        # official documentation (checked 2026-12-23). Marked
        # unsupported instead of inventing tool names. Users who find
        # document tools in their server's tools/list can wire them up
        # via config tool_overrides.
        "search": None,
        "read": None,
        "create": None,
        "list": None,
    },
    "wecom": {
        # No published fixed tool-name list; fill in from runtime
        # tools/list discovery or config tool_overrides. Unverified.
        "search": None,
        "read": None,
        "create": None,
        "list": None,
    },
}

DISPLAY_NAMES = {
    "tencent-docs": "Tencent Docs (腾讯文档)",
    "feishu": "Feishu / Lark (飞书)",
    "dingtalk": "DingTalk (钉钉)",
    "wecom": "WeCom (企业微信)",
}


def get_mapping(
    provider: str, operation: str, overrides: dict[str, str] | None = None
) -> ToolMapping | None:
    """Return the mapping for one operation, honoring config overrides."""
    base = MAPPINGS.get(provider, {}).get(operation)
    override_tool = (overrides or {}).get(operation)
    if override_tool:
        if base is not None:
            return ToolMapping(
                tool=override_tool,
                arg_map=base.arg_map,
                extra_args=base.extra_args,
                verified=False,
                notes="Tool name overridden in user config.",
            )
        # No base mapping: pass unified argument names through unchanged.
        return ToolMapping(
            tool=override_tool,
            arg_map={
                "keyword": "keyword",
                "file_id": "file_id",
                "title": "title",
                "content": "content",
                "folder_id": "folder_id",
            },
            verified=False,
            notes="User-configured tool; argument names passed through.",
        )
    return base
