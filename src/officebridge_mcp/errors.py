"""Unified error type and human-readable translations.

Tencent Docs error codes below are taken from the official open-platform
documentation (common error code table and per-endpoint error tables,
checked 2026-12-23):

- 400001  invalid request parameters
- 400006  resource operation not authorized (check the auth triple)
- 400007  request rate limit exceeded (official v3 table; note some
          third-party guides describe this code differently)
- 10313   Access-Token header missing/empty
- 10303   Open-Id header wrong or mismatched with the token
- 10302   Client-Id header wrong or mismatched with the token
- 37019   token validation failed (wrong or expired)
"""

from __future__ import annotations


class OfficeError(Exception):
    """An error surfaced to the MCP client in plain language."""

    def __init__(self, message: str, *, code: int | None = None, provider: str = ""):
        super().__init__(message)
        self.code = code
        self.provider = provider


_TENCENT_MESSAGES: dict[int, str] = {
    400001: "Invalid request parameters. Check the file id, type and other arguments.",
    400006: (
        "Not authorized. Check that TENCENT_DOCS_ACCESS_TOKEN, "
        "TENCENT_DOCS_CLIENT_ID and TENCENT_DOCS_OPEN_ID belong together "
        "and that the app has the required scopes."
    ),
    400007: "Rate limit exceeded. Slow down and retry later.",
    10313: "Access-Token header is empty. Set TENCENT_DOCS_ACCESS_TOKEN.",
    10303: "Open-Id is wrong or does not match the access token. Re-check TENCENT_DOCS_OPEN_ID.",
    10302: "Client-Id is wrong or does not match the access token. Re-check TENCENT_DOCS_CLIENT_ID.",
    37019: "Access token is invalid or expired. Re-run the OAuth flow to get a fresh token.",
}


def translate_tencent_error(code: int, msg: str = "") -> str:
    """Turn a Tencent Docs business error code into a plain-language message."""
    known = _TENCENT_MESSAGES.get(code)
    if known:
        return f"Tencent Docs error {code}: {known}" + (f" (upstream: {msg})" if msg else "")
    return f"Tencent Docs error {code}: {msg or 'unknown error'}"
