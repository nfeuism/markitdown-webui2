"""Optional MinerU cloud conversion through the official batch API."""

from __future__ import annotations

import io
import os
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from threading import Event
from typing import Any

import pymupdf
import requests

MINERU_APPLY_URL = "https://mineru.net/api/v4/file-urls/batch"
MINERU_RESULT_URL = "https://mineru.net/api/v4/extract-results/batch/{batch_id}"
MINERU_MAX_FILE_SIZE_MB = 200
MINERU_MAX_PDF_PAGES = 200
MINERU_SUPPORTED_EXTENSIONS = {
    "pdf",
    "doc",
    "docx",
    "ppt",
    "pptx",
    "xls",
    "xlsx",
    "png",
    "jpg",
    "jpeg",
    "jp2",
    "webp",
    "gif",
    "bmp",
    "html",
}


class MineruError(RuntimeError):
    """A user-facing MinerU API or result error."""


def _positive_float_env(name: str, default: float) -> float:
    try:
        value = float(os.getenv(name, str(default)))
        return value if value > 0 else default
    except ValueError:
        return default


def mineru_token_file() -> Path:
    configured = os.getenv("MINERU_API_TOKEN_FILE")
    if configured:
        return Path(configured).expanduser()
    return (
        Path.home()
        / "Library"
        / "Application Support"
        / "MarkItDownWebUI2"
        / "mineru-token"
    )


def get_mineru_token() -> str | None:
    token = os.getenv("MINERU_API_TOKEN", "").strip()
    if token:
        return token
    token_path = mineru_token_file()
    try:
        token = token_path.read_text(encoding="utf-8").strip()
    except (FileNotFoundError, OSError):
        return None
    return token or None


def get_mineru_capabilities() -> dict[str, Any]:
    return {
        "configured": get_mineru_token() is not None,
        "model": os.getenv("MINERU_MODEL_VERSION", "vlm"),
        "max_file_size_mb": MINERU_MAX_FILE_SIZE_MB,
        "max_pdf_pages": MINERU_MAX_PDF_PAGES,
        "token_file": str(mineru_token_file()),
    }


def _cancelled(cancel_event: Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        # Imported lazily to avoid making the cloud module depend on PDF OCR
        # during capability checks.
        from pdf_ocr import ConversionCancelled

        raise ConversionCancelled("Conversion cancelled")


def _api_json(response: requests.Response, action: str) -> dict[str, Any]:
    try:
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as error:
        raise MineruError(f"MinerU {action} request failed: {error}") from error
    except ValueError as error:
        raise MineruError(f"MinerU {action} returned invalid JSON") from error
    if payload.get("code") != 0:
        message = payload.get("msg") or "unknown API error"
        raise MineruError(f"MinerU {action} failed: {message}")
    return payload


def _validate_source(source: Path) -> int | None:
    extension = source.suffix.lower().lstrip(".")
    if extension not in MINERU_SUPPORTED_EXTENSIONS:
        raise MineruError(f"MinerU does not support {source.suffix or 'this file type'}")
    size_limit = MINERU_MAX_FILE_SIZE_MB * 1024 * 1024
    if source.stat().st_size > size_limit:
        raise MineruError(
            f"MinerU cloud accepts files up to {MINERU_MAX_FILE_SIZE_MB} MB"
        )
    if extension != "pdf":
        return None
    try:
        with pymupdf.open(source) as document:
            page_count = document.page_count
    except Exception as error:
        raise MineruError(f"Unable to inspect PDF before cloud upload: {error}") from error
    if page_count > MINERU_MAX_PDF_PAGES:
        raise MineruError(
            f"MinerU cloud accepts PDFs up to {MINERU_MAX_PDF_PAGES} pages"
        )
    return page_count


def _markdown_from_zip(content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            candidates = [
                name
                for name in archive.namelist()
                if name == "full.md" or name.endswith("/full.md")
            ]
            if not candidates:
                raise MineruError("MinerU result archive does not contain full.md")
            markdown = archive.read(sorted(candidates, key=len)[0]).decode("utf-8")
    except zipfile.BadZipFile as error:
        raise MineruError("MinerU returned an invalid result archive") from error
    if not markdown.strip():
        raise MineruError("MinerU returned empty Markdown")
    return markdown.strip()


def convert_with_mineru(
    path: str | Path,
    progress_callback: Callable[[int, int], None] | None = None,
    cancel_event: Event | None = None,
    api_token: str | None = None,
    session: Any = requests,
) -> tuple[str, str]:
    """Upload one file, poll MinerU, and return its ``full.md`` result."""
    source = Path(path).expanduser().resolve()
    page_count = _validate_source(source)
    token = (api_token or "").strip() or get_mineru_token()
    if token is None:
        raise MineruError(
            "MinerU cloud is not configured. Save the API token in "
            f"{mineru_token_file()} and restart the service."
        )

    _cancelled(cancel_event)
    headers = {"Authorization": f"Bearer {token}"}
    model_version = (
        "MinerU-HTML"
        if source.suffix.lower() == ".html"
        else os.getenv("MINERU_MODEL_VERSION", "vlm")
    )
    file_entry: dict[str, Any] = {"name": source.name}
    if source.suffix.lower() != ".html":
        file_entry["is_ocr"] = True
    request_payload = {
        "files": [file_entry],
        "model_version": model_version,
        "language": os.getenv("MINERU_LANGUAGE", "ch"),
        "enable_table": True,
        "enable_formula": True,
    }
    request_timeout = _positive_float_env("MINERU_REQUEST_TIMEOUT", 60)
    response = session.post(
        MINERU_APPLY_URL,
        headers={**headers, "Content-Type": "application/json"},
        json=request_payload,
        timeout=request_timeout,
    )
    payload = _api_json(response, "upload-link")
    data = payload.get("data") or {}
    batch_id = data.get("batch_id")
    file_urls = data.get("file_urls") or []
    if not batch_id or len(file_urls) != 1:
        raise MineruError("MinerU did not return a valid batch ID and upload URL")

    _cancelled(cancel_event)
    with source.open("rb") as file_handle:
        upload_response = session.put(
            file_urls[0],
            data=file_handle,
            timeout=_positive_float_env("MINERU_UPLOAD_TIMEOUT", 600),
        )
    try:
        upload_response.raise_for_status()
    except requests.RequestException as error:
        raise MineruError(f"MinerU file upload failed: {error}") from error

    if progress_callback is not None and page_count:
        progress_callback(0, page_count)

    deadline = time.monotonic() + _positive_float_env("MINERU_POLL_TIMEOUT", 3600)
    poll_interval = _positive_float_env("MINERU_POLL_INTERVAL", 3)
    result_url = MINERU_RESULT_URL.format(batch_id=batch_id)
    while True:
        _cancelled(cancel_event)
        if time.monotonic() >= deadline:
            raise MineruError("MinerU parsing timed out")
        poll = session.get(
            result_url,
            headers=headers,
            timeout=request_timeout,
        )
        poll_payload = _api_json(poll, "status")
        results = (poll_payload.get("data") or {}).get("extract_result") or []
        if not results:
            time.sleep(poll_interval)
            continue
        result = results[0]
        state = result.get("state")
        progress = result.get("extract_progress") or {}
        current = int(progress.get("extracted_pages") or 0)
        total = int(progress.get("total_pages") or page_count or 0)
        if progress_callback is not None and total:
            progress_callback(current, total)
        if state == "failed":
            raise MineruError(
                f"MinerU parsing failed: {result.get('err_msg') or 'unknown error'}"
            )
        if state == "done":
            zip_url = result.get("full_zip_url")
            if not zip_url:
                raise MineruError("MinerU completed without a result archive")
            archive_response = session.get(
                zip_url,
                timeout=_positive_float_env("MINERU_DOWNLOAD_TIMEOUT", 600),
            )
            try:
                archive_response.raise_for_status()
            except requests.RequestException as error:
                raise MineruError(f"MinerU result download failed: {error}") from error
            markdown = _markdown_from_zip(archive_response.content)
            if progress_callback is not None and total:
                progress_callback(total, total)
            return markdown, f"MinerU Cloud ({model_version})"
        time.sleep(poll_interval)


__all__ = [
    "MINERU_MAX_FILE_SIZE_MB",
    "MINERU_MAX_PDF_PAGES",
    "MineruError",
    "convert_with_mineru",
    "get_mineru_capabilities",
    "get_mineru_token",
    "mineru_token_file",
]
