"""Tencent Docs (腾讯文档) adapter.

Endpoints and auth follow the official Tencent Docs open-platform
documentation (docs.qq.com/open/document/app/, checked 2026-12-23):

- Base URL: https://docs.qq.com/openapi
- Auth: three headers on every request — Access-Token, Client-Id, Open-Id
- Response envelope: {"ret": 0, "msg": "Succeed", "data": {...}}
- GET  /drive/v2/search?searchKey=..&searchType=title&offset=..&size=..
- GET  /drive/v2/folders/{folderID}
- GET  /drive/v2/files/{fileID}/metadata
- POST /drive/v2/files            (form: title, type, folderID)
- GET  /doc/v3/{fileId}           (document content)
- GET  /drive/v2/util/resource-use (API usage)

Credentials come only from environment variables; nothing is hard-coded
and nothing is logged.
"""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

import httpx

from ..errors import OfficeError, translate_tencent_error
from ..models import OfficeDocument, OfficeFile
from .base import OfficeProvider

BASE_URL = "https://docs.qq.com/openapi"

ENV_ACCESS_TOKEN = "TENCENT_DOCS_ACCESS_TOKEN"
ENV_CLIENT_ID = "TENCENT_DOCS_CLIENT_ID"
ENV_OPEN_ID = "TENCENT_DOCS_OPEN_ID"

#: Document types accepted by POST /drive/v2/files (official docs).
DOC_TYPES = ("doc", "sheet", "form", "slide", "mind", "flowchart", "smartsheet")


class TencentDocsProvider(OfficeProvider):
    name = "tencent-docs"
    display_name = "Tencent Docs (腾讯文档)"

    def __init__(
        self,
        access_token: str | None = None,
        client_id: str | None = None,
        open_id: str | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 30.0,
    ):
        self._access_token = access_token or os.environ.get(ENV_ACCESS_TOKEN, "")
        self._client_id = client_id or os.environ.get(ENV_CLIENT_ID, "")
        self._open_id = open_id or os.environ.get(ENV_OPEN_ID, "")
        self._transport = transport
        self._timeout = timeout

    # -- plumbing ---------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        missing = [
            name
            for name, value in (
                (ENV_ACCESS_TOKEN, self._access_token),
                (ENV_CLIENT_ID, self._client_id),
                (ENV_OPEN_ID, self._open_id),
            )
            if not value
        ]
        if missing:
            raise OfficeError(
                "Tencent Docs credentials are not configured. Set "
                + ", ".join(missing)
                + " in the MCP server environment. See the README for how to "
                "register a developer app and run the OAuth flow.",
                provider=self.name,
            )
        return {
            "Access-Token": self._access_token,
            "Client-Id": self._client_id,
            "Open-Id": self._open_id,
            "Accept": "application/json",
        }

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        form: dict[str, Any] | None = None,
    ) -> Any:
        headers = self._headers()
        async with httpx.AsyncClient(
            base_url=BASE_URL, transport=self._transport, timeout=self._timeout
        ) as client:
            try:
                response = await client.request(
                    method, path, params=params, data=form, headers=headers
                )
            except httpx.HTTPError as exc:
                raise OfficeError(
                    f"Could not reach Tencent Docs API: {exc}", provider=self.name
                ) from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise OfficeError(
                f"Tencent Docs API returned non-JSON (HTTP {response.status_code}).",
                provider=self.name,
            ) from exc
        ret = payload.get("ret", 0)
        if ret != 0:
            raise OfficeError(
                translate_tencent_error(int(ret), str(payload.get("msg", ""))),
                code=int(ret),
                provider=self.name,
            )
        return payload.get("data")

    def _to_file(self, item: dict[str, Any]) -> OfficeFile:
        return OfficeFile(
            id=str(item.get("ID", "")),
            title=str(item.get("title", "")),
            type=str(item.get("type", "")),
            url=str(item.get("url", "")),
            provider=self.name,
            owner_name=str(item.get("ownerName", "")),
            created_at=item.get("createTime"),
            modified_at=item.get("lastModifyTime"),
            raw=item,
        )

    def _to_files(self, data: Any) -> list[OfficeFile]:
        items: list[dict[str, Any]] = []
        if isinstance(data, dict):
            items = data.get("list") or []
        elif isinstance(data, list):
            items = data
        return [self._to_file(item) for item in items if isinstance(item, dict)]

    # -- unified interface --------------------------------------------------

    async def search(self, keyword: str, *, limit: int = 20, offset: int = 0) -> list[OfficeFile]:
        data = await self._request(
            "GET",
            "/drive/v2/search",
            params={
                "searchKey": keyword,
                "searchType": "title",
                "offset": offset,
                "size": max(1, min(limit, 50)),
            },
        )
        return self._to_files(data)

    async def list_folder(self, folder_id: str = "/") -> list[OfficeFile]:
        data = await self._request(
            "GET", f"/drive/v2/folders/{quote(folder_id, safe='')}"
        )
        return self._to_files(data)

    async def metadata(self, file_id: str) -> OfficeFile:
        data = await self._request(
            "GET", f"/drive/v2/files/{quote(file_id, safe='')}/metadata"
        )
        if not isinstance(data, dict):
            raise OfficeError("Unexpected metadata response from Tencent Docs.", provider=self.name)
        return self._to_file(data)

    async def read(self, file_id: str) -> OfficeDocument:
        data = await self._request("GET", f"/doc/v3/{quote(file_id, safe='')}")
        return OfficeDocument(id=file_id, provider=self.name, type="doc", content=data)

    async def create(self, title: str, *, doc_type: str = "doc", folder_id: str = "/") -> OfficeFile:
        if doc_type not in DOC_TYPES:
            raise OfficeError(
                f"Unsupported doc_type {doc_type!r}. Choose one of: {', '.join(DOC_TYPES)}.",
                provider=self.name,
            )
        if len(title) > 36:
            raise OfficeError(
                "Title is too long: Tencent Docs limits titles to 36 characters.",
                provider=self.name,
            )
        data = await self._request(
            "POST",
            "/drive/v2/files",
            form={"title": title, "type": doc_type, "folderID": folder_id},
        )
        if not isinstance(data, dict):
            raise OfficeError("Unexpected create response from Tencent Docs.", provider=self.name)
        return self._to_file(data)

    async def usage(self) -> dict[str, Any]:
        data = await self._request("GET", "/drive/v2/util/resource-use")
        return data if isinstance(data, dict) else {"raw": data}
