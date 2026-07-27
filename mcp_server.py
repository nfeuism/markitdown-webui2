#!/usr/bin/env python3
"""Local stdio MCP server for MarkItDown WebUI 2."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Literal

# Isolate from any parent venv that may pollute sys.path (e.g. Hermes Agent's
# bundled venv) — ensure the project's own .venv site-packages are searched
# first so native dependencies (Pillow, onnxruntime) load correctly.
_VENV = os.path.dirname(os.path.dirname(sys.executable))
_SITE_PACKAGES = os.path.join(_VENV, "Lib", "site-packages") if os.name == "nt" else os.path.join(
    _VENV, "lib", f"python{sys.version_info.major}.{sys.version_info.minor}", "site-packages"
)
if os.path.isdir(_SITE_PACKAGES):
    while _SITE_PACKAGES in sys.path:
        sys.path.remove(_SITE_PACKAGES)
    sys.path.insert(0, _SITE_PACKAGES)

from mcp.server.fastmcp import FastMCP

from converter_service import convert_path
from local_ocr import IMAGE_EXTENSIONS, get_ocr_capabilities

OcrEngine = Literal[
    "auto", "mineru", "unlimited", "rapidocr-gpu", "rapidocr-cpu", "tesseract"
]

MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "500"))
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

mcp = FastMCP(
    "markitdown-webui2",
    instructions=(
        "Convert local documents and images to Markdown. Use ocr_image for "
        "screenshots or scans and convert_file for other supported files. "
        "Auto, RapidOCR, Tesseract, and experimental Unlimited-OCR run locally. "
        "MinerU is optional and uploads the selected file to its cloud API."
    ),
)


def _checked_file(path: str) -> Path:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"File does not exist: {source}")
    if source.stat().st_size > MAX_FILE_SIZE_BYTES:
        raise ValueError(f"File exceeds the {MAX_FILE_SIZE_MB} MB limit")
    return source


def _convert(
    file_path: str,
    ocr_engine: OcrEngine,
    output_path: str | None,
    tesseract_languages: str | None,
) -> dict:
    source = _checked_file(file_path)
    result = convert_path(
        source,
        ocr_engine=ocr_engine,
        tesseract_languages=tesseract_languages,
    )
    payload = result.to_dict()
    if output_path:
        destination = Path(output_path).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(result.markdown + "\n", encoding="utf-8")
        payload["output_path"] = str(destination)
    return payload


@mcp.tool()
def ocr_status() -> dict:
    """Report local OCR engines and optional MinerU configuration status."""
    return get_ocr_capabilities()


@mcp.tool()
def convert_file(
    file_path: str,
    ocr_engine: OcrEngine = "auto",
    output_path: str | None = None,
    tesseract_languages: str | None = None,
) -> dict:
    """Convert a local document or image to Markdown.

    ``tesseract_languages`` accepts installed models joined with ``+``, such
    as ``chi_sim+eng`` or ``jpn+eng``.
    """
    return _convert(file_path, ocr_engine, output_path, tesseract_languages)


@mcp.tool()
def ocr_image(
    file_path: str,
    ocr_engine: OcrEngine = "auto",
    output_path: str | None = None,
    tesseract_languages: str | None = None,
) -> dict:
    """OCR a local image and return layout-aware Markdown."""
    source = _checked_file(file_path)
    if source.suffix.lower().lstrip(".") not in IMAGE_EXTENSIONS:
        raise ValueError("ocr_image accepts JPG, PNG, WebP, BMP, or TIFF files")
    return _convert(
        str(source),
        ocr_engine,
        output_path,
        tesseract_languages,
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
