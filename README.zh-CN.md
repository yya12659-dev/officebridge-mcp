# OfficeBridge MCP

**一套 MCP 接口，管中国四大办公平台。**

腾讯文档、飞书、钉钉、企业微信都有官方 MCP 服务器——但四套工具名、四种鉴权，
而且没法跨平台搜索、跨平台搬文档。国内团队经常同时用两三个办公套件，
AI Agent 学完四套接口，还是答不了「周报在哪，帮我找出来」。

OfficeBridge 是官方服务器之上的**聚合层**，不重写各平台 API。它连接每个平台的
官方 MCP 服务器，对外提供一套统一工具，并补上官方都不做的两件事：

- **跨平台搜索**：一个关键词并发搜所有已配置平台，结果合并并标注来源。
- **跨平台搬运**：在一个平台读文档，在另一个平台新建（比如飞书 → 腾讯文档）。

[English README](README.md)

## 工具

| 工具 | 作用 |
| --- | --- |
| `office_providers()` | 平台列表、配置状态、操作到官方工具的映射 |
| `office_search(keyword, provider="all")` | 搜单个平台，或一次搜全部已配置平台 |
| `office_read(file_id, provider)` | 读文档内容 |
| `office_list(provider, folder_id="")` | 列文件 / 空间节点 |
| `office_create(title, provider, content="")` | 新建文档（**会真实写入账号**） |
| `office_copy(file_id, source_provider, target_provider)` | 跨平台复制文档（**会真实写入目标账号**） |

`provider` 取值：`tencent-docs`、`feishu`、`dingtalk`、`wecom`。

## 工作原理

```
AI 客户端（Codex / Claude / Cursor / ...）
        │  统一工具：office_search、office_read、office_copy ...
        ▼
   OfficeBridge  ── mappings.py：统一操作 -> 官方工具名
        │
        ├── streamable HTTP ──► 腾讯文档官方 MCP（docs.qq.com/openapi/mcp）
        ├── stdio (npx) ──────► 飞书官方 @larksuiteoapi/lark-mcp
        ├── stdio (npx) ──────► 钉钉官方 dingtalk-mcp
        └── streamable HTTP ──► 企业微信官方 MCP（机器人授权 URL）
```

官方改了工具名，改 [`mappings.py`](src/officebridge_mcp/mappings.py) 一行即可，
或者在配置文件里写 `tool_overrides`，连代码都不用动。

### 平台状态（2026-12-23 核实）

| 平台 | 官方 MCP | OfficeBridge 文档能力 |
| --- | --- | --- |
| 腾讯文档 | 托管于 `docs.qq.com/openapi/mcp`，个人 token | 搜索/读/建/列已映射到官方文档工具（`search_space_file`、`get_content`、`create_smartcanvas_by_markdown`、`query_space_node`）；参数名需对照实时 `tools/list` 确认 |
| 飞书 | `@larksuiteoapi/lark-mcp`（stdio，app id/secret） | 搜索/读/建/列已映射（`docx_builtin_search`、`docx_v1_document_raw_content`、`docx_v1_document_create`、`drive_v1_file_list`） |
| 钉钉 | `dingtalk-mcp`（stdio，client id/secret） | 官方 profiles 覆盖通讯录、日程、待办、机器人，**未见文档搜索/读取**；文档操作返回明确的不支持错误，可用 `tool_overrides` 自行接线 |
| 企业微信 | API 模式智能机器人授权后复制 MCP URL | 官方未公开固定工具名，映射为占位，需按运行时 `tools/list` 填 `tool_overrides`；读能力默认需管理员审批，文档权限 7 天过期 |

## 快速开始

```bash
pip install officebridge-mcp   # 或 uvx officebridge-mcp
cp config.example.json officebridge.json   # 然后编辑：启用需要的平台
```

凭证只用环境变量名引用（`${TENCENT_DOCS_TOKEN}` 等），不要把密钥粘进配置文件。
`officebridge.json` 默认被 git 忽略。

### 各平台凭证怎么拿

- **腾讯文档**：在官方 MCP 页面（docs.qq.com/openapi/mcp）获取个人 token，
  导出为 `TENCENT_DOCS_TOKEN`。
- **飞书**：在飞书开放平台创建应用，导出 `FEISHU_APP_ID` / `FEISHU_APP_SECRET`；
  需要用户身份时先按官方说明跑 `login`。
- **钉钉**：在钉钉开放平台创建企业应用，导出
  `DINGTALK_CLIENT_ID` / `DINGTALK_CLIENT_SECRET`。
- **企业微信**：创建 API 模式智能机器人并授权所需能力，把 MCP URL 放进
  `WECOM_MCP_URL`，再按服务器 `tools/list` 填 `tool_overrides`。

### 客户端配置

Codex（`~/.codex/config.toml`）：

```toml
[mcp_servers.officebridge]
command = "uvx"
args = ["officebridge-mcp"]
env = { OFFICEBRIDGE_CONFIG = "/path/to/officebridge.json" }
```

Claude Code / Cursor（`.mcp.json`）：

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

凭证环境变量也要出现在服务器进程环境里（加到上面的 `env`，或在 shell 配置里导出）。

## 可选 direct 模式（腾讯文档）

如果你已有腾讯文档开放平台 OAuth 凭证，把 `tencent-docs` 的
`"transport"` 设为 `"direct"` 可直连 REST API。默认推荐走官方 MCP 聚合模式。

## 安全

- 凭证只存在环境变量里，配置文件只有 `${NAME}` 引用，不记录日志。
- `office_create` / `office_copy` 会真实写文档，工具描述已要求 Agent 先向用户确认。
- OfficeBridge 只连接你配置的官方端点，无遥测、无第三方中转。

## 路线图

- 对照实时 `tools/list` 验证腾讯文档、飞书的参数名，发布官方版本兼容表。
- 企业微信工具发现助手，一键生成可粘贴的 `tool_overrides`。
- 钉钉官方出现文档 profile 后第一时间接入。
- 更多跨平台操作：统一日程/待办视图、批量迁移带进度。

## 开发

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest
```

测试 mock 下游 MCP 服务器，不需要真实凭证。

## 许可证

MIT。OfficeBridge 是独立开源项目，与腾讯、字节跳动、阿里巴巴及其办公产品无关；
平台名称仅用于说明互操作性。
