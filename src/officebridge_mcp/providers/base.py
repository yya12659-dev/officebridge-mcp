"""The unified office interface every adapter implements.

This is the core of OfficeBridge: MCP tools call these methods, and each
platform (Tencent Docs today; Feishu, DingTalk, WeCom next) supplies an
adapter that translates them to its own API. Clients learn one interface
instead of four.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..models import OfficeDocument, OfficeFile


class OfficeProvider(ABC):
    """Abstract office platform adapter."""

    #: Stable provider id used in tool arguments, e.g. "tencent-docs".
    name: str = ""
    #: Human-readable platform name.
    display_name: str = ""

    @abstractmethod
    async def search(self, keyword: str, *, limit: int = 20, offset: int = 0) -> list[OfficeFile]:
        """Search files by keyword."""

    @abstractmethod
    async def list_folder(self, folder_id: str = "/") -> list[OfficeFile]:
        """List a folder. "/" means the root folder where supported."""

    @abstractmethod
    async def metadata(self, file_id: str) -> OfficeFile:
        """Return metadata for one file."""

    @abstractmethod
    async def read(self, file_id: str) -> OfficeDocument:
        """Read a document's content."""

    @abstractmethod
    async def create(self, title: str, *, doc_type: str = "doc", folder_id: str = "/") -> OfficeFile:
        """Create a new blank document. This writes to the user's account."""

    @abstractmethod
    async def usage(self) -> dict[str, Any]:
        """Return API quota / usage information for the configured app."""
