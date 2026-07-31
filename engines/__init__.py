"""Conversion-engine adapters used by the WebUI, MCP server, and desktop app."""

from engines.base import EngineError, OcrAdapter
from engines.registry import create_ocr_adapter, engine_catalog

__all__ = ["EngineError", "OcrAdapter", "create_ocr_adapter", "engine_catalog"]
