# Contributing

Thanks for helping build the unified layer for China's office platforms.

## Ground rules

- **No guessed APIs.** Every platform endpoint must be verified against the
  platform's official documentation before it lands. If you cannot verify a
  request/response shape, say so in the PR and leave it out.
- **Credentials only from environment variables.** Never hard-code, log, or
  commit tokens, secrets, or personal ids.
- **Write operations must say so** in the tool description, so agents can
  confirm with the user first.

## Adding a provider adapter

1. Create `src/officebridge_mcp/providers/<platform>.py` implementing
   `OfficeProvider` (`search`, `list_folder`, `metadata`, `read`, `create`,
   `usage`).
2. Translate platform payloads into `OfficeFile` / `OfficeDocument` and
   platform error codes into plain-language `OfficeError` messages.
3. Register it in `registry.build_registry()` and remove it from
   `PLANNED_PROVIDERS`.
4. Add tests with `httpx.MockTransport` covering request construction,
   response parsing, and error translation. No live credentials in tests.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest
```

Keep PRs small and focused; update `CHANGELOG.md` under an "Unreleased"
heading.
