"""Page-by-page OCR fallback for scanned PDFs."""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from threading import Event

import pymupdf

from local_ocr import LocalOcrImageConverter, OCR_ENGINES


class ConversionCancelled(RuntimeError):
    """Raised when a caller cancels an in-progress conversion."""


def positive_int_env(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
        return value if value > 0 else default
    except ValueError:
        return default


def _pdf_ocr_engine(requested_engine: str) -> str:
    if requested_engine != "auto":
        return requested_engine
    engine = os.getenv("MARKITDOWN_PDF_OCR_ENGINE", "tesseract").lower()
    if engine not in OCR_ENGINES:
        raise RuntimeError(
            f"Unknown MARKITDOWN_PDF_OCR_ENGINE value: {engine}"
        )
    return engine


def ocr_scanned_pdf(
    path: str | Path,
    ocr_engine: str = "auto",
    tesseract_languages: str | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
    cancel_event: Event | None = None,
) -> tuple[str, str | None]:
    """Render and OCR a PDF one page at a time.

    Automatic image OCR prefers the layout-aware local model, but PDF fallback
    defaults to Tesseract because a large PDF may contain hundreds of pages.
    Users can override that choice with MARKITDOWN_PDF_OCR_ENGINE or an
    explicit WebUI OCR engine selection.
    """
    source = Path(path).expanduser().resolve()
    engine = _pdf_ocr_engine(ocr_engine)
    dpi = positive_int_env("MARKITDOWN_PDF_OCR_DPI", 200)
    image_converter = LocalOcrImageConverter(
        engine=engine,
        tesseract_languages=tesseract_languages,
    )
    sections: list[str] = []

    try:
        document = pymupdf.open(source)
    except Exception as exc:
        raise RuntimeError(f"Unable to open PDF for OCR: {exc}") from exc

    try:
        if document.page_count == 0:
            return "", None
        if progress_callback is not None:
            progress_callback(0, document.page_count)

        with tempfile.TemporaryDirectory(
            prefix="markitdown-pdf-ocr-",
            dir=source.parent,
        ) as temp_directory:
            temp_path = Path(temp_directory)
            for index in range(document.page_count):
                if cancel_event is not None and cancel_event.is_set():
                    raise ConversionCancelled("Conversion cancelled")
                page_number = index + 1
                print(
                    f"PDF OCR page {page_number}/{document.page_count}: "
                    f"{source.name}",
                    flush=True,
                )
                image_path = temp_path / f"page-{page_number}.png"
                page = document.load_page(index)
                pixmap = page.get_pixmap(
                    dpi=dpi,
                    alpha=False,
                    colorspace=pymupdf.csRGB,
                )
                pixmap.save(image_path)
                pixmap = None
                page = None

                try:
                    text = image_converter.convert_path(image_path).strip()
                finally:
                    image_path.unlink(missing_ok=True)

                if text:
                    sections.append(f"## 第 {page_number} 页\n\n{text}")
                if progress_callback is not None:
                    progress_callback(page_number, document.page_count)

        return "\n\n---\n\n".join(sections).strip(), image_converter.last_engine
    finally:
        document.close()
