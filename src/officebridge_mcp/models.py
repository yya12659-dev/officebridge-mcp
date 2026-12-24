"""Unified data model shared by every provider adapter.

Adapters translate platform-specific payloads into these shapes so MCP
clients see one consistent interface regardless of which office platform
sits underneath.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class OfficeFile:
    """A file or folder on some office platform."""

    id: str
    title: str
    type: str = ""
    url: str = ""
    provider: str = ""
    owner_name: str = ""
    created_at: int | None = None
    modified_at: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    def to_dict(self, *, include_raw: bool = False) -> dict[str, Any]:
        data = asdict(self)
        if not include_raw:
            data.pop("raw", None)
        return data


@dataclass
class OfficeDocument:
    """Readable content of a document."""

    id: str
    provider: str
    content: Any
    title: str = ""
    type: str = ""
    url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
