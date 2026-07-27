"""Local WebUI for document and image-to-Markdown conversion."""

from __future__ import annotations

import os
import sys
import time
import uuid
from pathlib import Path
from threading import Lock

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

from flask import Flask, jsonify, render_template, request, send_file, url_for
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

from converter_service import SUPPORTED_EXTENSIONS, convert_path
from local_ocr import (
    IMAGE_EXTENSIONS,
    OCR_ENGINES,
    get_ocr_capabilities,
    normalize_tesseract_languages,
)


def positive_int_env(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
        return value if value > 0 else default
    except ValueError:
        return default


app = Flask(__name__, template_folder="templates")
MAX_FILE_SIZE_MB = positive_int_env("MAX_FILE_SIZE_MB", 500)
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024
CLEANUP_AGE_HOURS = positive_int_env("CLEANUP_AGE_HOURS", 1)
UPLOAD_DIR = Path(os.getenv("MARKITDOWN_UPLOAD_DIR", "uploads")).resolve()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE_BYTES + 2 * 1024 * 1024
conversion_lock = Lock()


def allowed_file(filename: str) -> bool:
    return Path(filename).suffix.lower().lstrip(".") in SUPPORTED_EXTENSIONS


def sanitize_uploaded_name(filename: str) -> str:
    """Return a filesystem-safe filename that preserves the original extension.

    ``werkzeug.utils.secure_filename`` strips any character that is not ASCII,
    which means non-ASCII stems (e.g. ``中文文件``) collapse to an empty string
    and the suffix is dropped too. Downstream tools like MarkItDown rely on the
    suffix to pick the right converter, so we sanitize the stem and reattach a
    suffix we already validated against :data:`SUPPORTED_EXTENSIONS`.
    """
    extension = Path(filename).suffix.lower()
    if extension.startswith(".") and extension.lstrip(".").lower() in SUPPORTED_EXTENSIONS:
        safe_stem = secure_filename(Path(filename).stem) or "file"
        return f"{safe_stem}{extension}"
    safe_name = secure_filename(filename)
    return safe_name or "file"


@app.get("/")
def index():
    return render_template(
        "index.html",
        max_file_size_mb=MAX_FILE_SIZE_MB,
        max_file_size_bytes=MAX_FILE_SIZE_BYTES,
        ocr_capabilities=get_ocr_capabilities(),
    )


@app.get("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "ocr": get_ocr_capabilities(),
            "sys_path_preview": [
                p for p in sys.path if p
            ][:5],
        }
    )


@app.get("/api/ocr-capabilities")
def ocr_capabilities():
    return jsonify(get_ocr_capabilities())


@app.errorhandler(RequestEntityTooLarge)
def file_too_large(_error):
    return jsonify({"error": f"File exceeds the {MAX_FILE_SIZE_MB} MB limit."}), 413


@app.post("/convert")
def convert_file():
    if not conversion_lock.acquire(blocking=False):
        return jsonify({"error": "Another conversion is running. Try again shortly."}), 429

    input_path: Path | None = None
    try:
        uploaded = request.files.get("file")
        if uploaded is None or not uploaded.filename:
            return jsonify({"error": "Choose a file first."}), 400
        if not allowed_file(uploaded.filename):
            return jsonify({"error": "This file type is not supported."}), 400

        engine = request.form.get("ocr_engine", "auto").lower()
        if engine not in OCR_ENGINES:
            return jsonify({"error": "Unknown OCR engine."}), 400
        try:
            tesseract_languages = normalize_tesseract_languages(
                request.form.get("tesseract_languages")
            )
        except ValueError as error:
            return jsonify({"error": str(error)}), 400

        safe_name = sanitize_uploaded_name(uploaded.filename)
        input_path = UPLOAD_DIR / f"{uuid.uuid4()}_{safe_name}"
        uploaded.save(input_path)
        if input_path.stat().st_size > MAX_FILE_SIZE_BYTES:
            return jsonify({"error": f"File exceeds the {MAX_FILE_SIZE_MB} MB limit."}), 413

        result = convert_path(
            input_path,
            ocr_engine=engine,
            tesseract_languages=tesseract_languages,
        )
        output_name = f"{uuid.uuid4()}_{Path(safe_name).stem}_converted.md"
        output_path = UPLOAD_DIR / output_name
        output_path.write_text(result.markdown + "\n", encoding="utf-8")
        return jsonify(
            {
                "success": True,
                "content_preview": (
                    result.markdown[:800] + "…"
                    if len(result.markdown) > 800
                    else result.markdown
                ),
                "download_url": url_for("download_file", filename=output_name),
                "file_type": result.mime_type,
                "ocr_engine": result.ocr_engine,
            }
        )
    except Exception as error:
        app.logger.exception("Conversion failed")
        return jsonify({"error": f"Conversion failed: {error}"}), 500
    finally:
        if input_path is not None:
            input_path.unlink(missing_ok=True)
        conversion_lock.release()


@app.get("/download/<filename>")
def download_file(filename: str):
    safe_name = secure_filename(filename)
    # ``secure_filename`` collapses an all-non-ASCII input to an empty string,
    # which would otherwise compare equal to itself and let the request through.
    if not safe_name or safe_name != filename or not Path(UPLOAD_DIR, safe_name).is_file():
        return jsonify({"error": "File not found."}), 404
    return send_file(UPLOAD_DIR / safe_name, as_attachment=True, download_name=safe_name)


@app.post("/cleanup")
def cleanup_files():
    cutoff = time.time() - CLEANUP_AGE_HOURS * 3600
    removed = 0
    for path in UPLOAD_DIR.iterdir():
        if path.is_file() and path.stat().st_mtime < cutoff:
            path.unlink()
            removed += 1
    return jsonify({"success": True, "removed": removed})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5001")), debug=False)
