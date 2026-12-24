# OfficeBridge MCP

**One MCP interface for China's four office platforms.**

Tencent Docs (腾讯文档), Feishu/Lark (飞书), DingTalk (钉钉) and WeCom
(企业微信) each ship an official MCP server — with four different tool
sets, four auth flows, and no way to search or move documents *across*
platforms. Chinese teams routinely live in two or three of these suites
at once, so an AI agent ends up learning four interfaces and still
cannot answer "find the weekly report, wherever it is".

OfficeBridge is an **aggregation layer** over the official servers. It
does not reimplement platform APIs. It connects to each platform's
official MCP server, exposes one unified tool set, and adds the two
operations no single official server provides:

- **Cross-platform search** — one query fans out to every configured
  platform concurrently; results are merged and tagged by source.
- **Cross-platform copy** — read a document on one platform, create it
  on another (e.g. Feishu → Tencent Docs).

[中文说明](README.zh-CN.md)

## Tools

| Tool | What it does |
| --- | --- |
| `office_providers()` | Platforms, configuration status, operation→tool mapping |
| `office_search(keyword, provider="all")` | Search one platform, or all configured platforms at once |
| `office_read(file_id, provider)` | Read document content |
| `office_list(provider, folder_id="")` | List files / space nodes |
| `office_create(title, provider, content="")` | Create a document (**writes to the real account**) |
| `office_copy(file_id, source_provider, target_provider)` | Copy a document across platforms (**writes to the target account**) |

`provider` is one of `tencent-docs`, `feishu`, `dingtalk`, `wecom`.

## How it works

```
AI client (Codex / Claude / Cursor / ...)
        │  unified tools: office_search, office_read, office_copy, ...
        ▼
   OfficeBridge  ── mappings.py: unified op -> official tool name
        │
        ├── streamable HTTP ──► Tencent Docs official MCP (docs.qq.com/openapi/mcp)
        ├── stdio (npx) ──────► Feishu official @larksuiteoapi/lark-mcp
        ├── stdio (npx) ──────► DingTalk official dingtalk-mcp
        └── streamable HTTP ──► WeCom official MCP (per-robot URL)
```

When a platform renames an official tool, the fix is a one-line change
in [`mappings.py`](src/officebridge_mcp/mappings.py) — or a
`tool_overrides` entry in your config, no code change at all.

### Platform status (checked 2026-12-23)

| Platform | Official MCP | Document tools in OfficeBridge |
| --- | --- | --- |
| Tencent Docs | Hosted at `docs.qq.com/openapi/mcp`, personal token | search / read / create / list mapped to documented tools (`search_space_file`, `get_content`, `create_smartcanvas_by_markdown`, `query_space_node`); argument names to confirm against live `tools/list` |
| Feishu / Lark | `@larksuiteoapi/lark-mcp` (stdio, app id/secret) | search / read / create / list mapped (`docx_builtin_search`, `docx_v1_document_raw_content`, `docx_v1_document_create`, `drive_v1_file_list`) |
| DingTalk | `dingtalk-mcp` (stdio, client id/secret) | Official profiles cover contacts, calendar, todos, bots; **no document search/read profile found** — document ops report a clear unsupported error until wired via `tool_overrides` |
| WeCom | Per-robot streamable-HTTP URL after authorization | No published fixed tool-name list; mappings are placeholders to fill from runtime `tools/list` discovery via `tool_overrides`. Read capabilities need admin approval by default; document grants expire after 7 days |

## Quick start

```bash
pip install officebridge-mcp   # or: uvx officebridge-mcp
cp config.example.json officebridge.json   # then edit: enable platforms
```

Credentials are referenced by environment-variable name only
(`${TENCENT_DOCS_TOKEN}` etc.) — never paste secrets into the config
file. `officebridge.json` is git-ignored by default.

### Getting credentials, per platform

- **Tencent Docs**: get a personal token from the official MCP page
  (docs.qq.com/openapi/mcp), export it as `TENCENT_DOCS_TOKEN`.
- **Feishu**: create an app on the Feishu open platform, export
  `FEISHU_APP_ID` / `FEISHU_APP_SECRET`. For user-identity access, run
  the official server's `login` flow first (see its README).
- **DingTalk**: create an enterprise app on the DingTalk open platform,
  export `DINGTALK_CLIENT_ID` / `DINGTALK_CLIENT_SECRET`.
- **WeCom**: create an API-mode smart robot, authorize the capabilities
  you need, copy its MCP URL into `WECOM_MCP_URL`, then fill
  `tool_overrides` from the server's `tools/list`.

### Client configuration

Codex (`~/.codex/config.toml`):

```toml
[mcp_servers.officebridge]
command = "uvx"
args = ["officebridge-mcp"]
env = { OFFICEBRIDGE_CONFIG = "/path/to/officebridge.json" }
```

Claude Code / Cursor (`.mcp.json`):

```json
{
  "mcpServers": {
    "officebridge": {
      "command": "uvx",
      "args": ["officebridge-mcp"],
      "env": { "OFFICEBRIDGE_CONFIG": "/path/to/officebridge.json" }
    }
  }
}
```

Credential environment variables must also be present in the server
process environment (add them to `env` above, or export them in your
shell profile).

## Optional direct mode (Tencent Docs)

If you already hold Tencent Docs open-platform OAuth credentials, set
`"transport": "direct"` for `tencent-docs` to call the REST API
directly instead of the official MCP server. Aggregation over official
servers is the default and recommended path.

## Security

- Credentials live only in environment variables; the config file holds
  `${NAME}` references. Nothing is logged.
- `office_create` / `office_copy` write real documents. The tool
  descriptions instruct agents to confirm with the user first.
- OfficeBridge talks only to the official platform endpoints you
  configure. No telemetry, no third-party relay.

## Roadmap

- Verify argument names against live `tools/list` for Tencent Docs and
  Feishu; publish a mapping-compatibility table per official release.
- WeCom tool discovery helper (`officebridge discover wecom`) that
  prints ready-to-paste `tool_overrides`.
- DingTalk document support if/when an official profile appears.
- More cross-platform operations: unified calendar/todo view, batch
  migration with progress reporting.

## Development

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest
```

Tests mock the downstream MCP servers; no real credentials needed.

## License

MIT. OfficeBridge is an independent open-source project, not affiliated
with Tencent, ByteDance, Alibaba or their office products. Platform
names are used only to describe interoperability.

<!-- mcp-name: io.github.yya12659-dev/officebridge-mcp -->
