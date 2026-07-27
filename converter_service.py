"""Shared document conversion service for the WebUI and MCP server."""

from __future__ import annotations

import mimetypes
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Event

from markitdown import MarkItDown

from local_ocr import IMAGE_EXTENSIONS, LocalOcrImageConverter, OCR_ENGINES
from mineru_cloud import convert_with_mineru
from pdf_ocr import ConversionCancelled, ocr_scanned_pdf

DOCUMENT_EXTENSIONS = {
    "pdf",
    "docx",
    "doc",
    "pptx",
    "ppt",
    "xlsx",
    "xls",
    "html",
    "htm",
    "csv",
    "json",
    "xml",
    "txt",
    "md",
}
SUPPORTED_EXTENSIONS = DOCUMENT_EXTENSIONS | IMAGE_EXTENSIONS


@dataclass(frozen=True)
class ConversionOutput:
    markdown: str
    source_path: str
    mime_type: str
    ocr_engine: str | None

    def to_dict(self) -> dict[str, str | None]:
        return asdict(self)


def is_supported(path: str | Path) -> bool:
    return Path(path).suffix.lower().lstrip(".") in SUPPORTED_EXTENSIONS


def convert_path(
    path: str | Path,
    ocr_engine: str = "auto",
    tesseract_languages: str | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    cancel_event: Event | None = None,
    mineru_api_token: str | None = None,
) -> ConversionOutput:
    """Convert one local file, with OCR fallback for images and scanned PDFs."""
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"File does not exist: {source}")
    if not is_supported(source):
        raise ValueError(f"Unsupported file type: {source.suffix or '(none)'}")
    if ocr_engine not in OCR_ENGINES:
        raise ValueError(f"Unknown OCR engine: {ocr_engine}")
    if cancel_event is not None and cancel_event.is_set():
        raise ConversionCancelled("Conversion cancelled")

    extension = source.suffix.lower().lstrip(".")
    if ocr_engine == "mineru":
        markdown, ocr_engine_name = convert_with_mineru(
            source,
            progress_callback=progress_callback,
            cancel_event=cancel_event,
            api_token=mineru_api_token,
        )
        mime_type = (
            mimetypes.guess_type(source.name)[0] or "application/octet-stream"
        )
        return ConversionOutput(
            markdown=markdown,
            source_path=str(source),
            mime_type=mime_type,
            ocr_engine=ocr_engine_name,
        )

    image_converter = None
    markitdown = MarkItDown(enable_plugins=False)
    if extension in IMAGE_EXTENSIONS:
        image_converter = LocalOcrImageConverter(
            engine=ocr_engine,
            tesseract_languages=tesseract_languages,
        )
        markitdown.register_converter(image_converter, priority=-1.0)

    ocr_engine_name = image_converter.last_engine if image_converter else None
    # An empty source file (think a blank .txt or an empty .html stub) is
    # legitimate input -- MarkItDown returns an empty string, which is the
    # correct outcome, not a failure. Only flag *non-empty* documents that
    # produced nothing as a real conversion error (OCR silence, etc.).
    if source.stat().st_size == 0:
        markdown = ""
    else:
        result = markitdown.convert(str(source))
        if cancel_event is not None and cancel_event.is_set():
            raise ConversionCancelled("Conversion cancelled")
        markdown = result.text_content.strip()
        if image_converter is not None:
            ocr_engine_name = image_converter.last_engine
        if not markdown and extension == "pdf":
            markdown, ocr_engine_name = ocr_scanned_pdf(
                source,
                ocr_engine=ocr_engine,
                tesseract_languages=tesseract_languages,
                progress_callback=progress_callback,
                cancel_event=cancel_event,
            )
        if not markdown:
            raise RuntimeError("Conversion returned empty Markdown")

    mime_type = mimetypes.guess_type(source.name)[0] or "application/octet-stream"
    return ConversionOutput(
        markdown=markdown,
        source_path=str(source),
        mime_type=mime_type,
        ocr_engine=ocr_engine_name,
    )
