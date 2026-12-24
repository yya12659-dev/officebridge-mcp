"""Optional direct-API adapters (aggregation over official MCP
servers is the default path; see aggregator.py)."""

from .base import OfficeProvider
from .tencent_docs import TencentDocsProvider

__all__ = ["OfficeProvider", "TencentDocsProvider"]
