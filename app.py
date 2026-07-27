"""Local WebUI for document and image-to-Markdown conversion."""

from __future__ import annotations

import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, Lock, Thread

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
from mineru_cloud import get_mineru_token
from pdf_ocr import ConversionCancelled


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
jobs_lock = Lock()


@dataclass
class ConversionJob:
    id: str
    input_path: Path
    output_name: str
    ocr_engine: str
    tesseract_languages: str
    mineru_api_token: str | None = field(default=None, repr=False)
    status: str = "queued"
    phase: str = "Waiting to start"
    current_page: int = 0
    total_pages: int = 0
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    error: str | None = None
    mime_type: str | None = None
    used_ocr_engine: str | None = None
    content_preview: str | None = None
    cancel_event: Event = field(default_factory=Event, repr=False)

    def payload(self) -> dict:
        progress = (
            round(self.current_page / self.total_pages * 100)
            if self.total_pages
            else None
        )
        return {
            "id": self.id,
            "status": self.status,
            "phase": self.phase,
            "current_page": self.current_page,
            "total_pages": self.total_pages,
            "progress": progress,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
            "file_type": self.mime_type,
            "ocr_engine": self.used_ocr_engine,
            "content_preview": self.content_preview,
        }


conversion_jobs: dict[str, ConversionJob] = {}


def update_job(job: ConversionJob, **changes) -> None:
    with jobs_lock:
        for name, value in changes.items():
            setattr(job, name, value)


def job_payload(job: ConversionJob) -> dict:
    with jobs_lock:
        payload = job.payload()
    if job.status == "completed":
        payload["download_url"] = url_for(
            "download_file",
            filename=job.output_name,
        )
    return payload


def run_conversion_job(job: ConversionJob) -> None:
    lock_acquired = False
    try:
        while not conversion_lock.acquire(timeout=0.2):
            if job.cancel_event.is_set():
                raise ConversionCancelled("Conversion cancelled")
        lock_acquired = True
        if job.cancel_event.is_set():
            raise ConversionCancelled("Conversion cancelled")
        update_job(
            job,
            status="running",
            phase=(
                "Uploading securely to MinerU"
                if job.ocr_engine == "mineru"
                else "Reading document"
            ),
            started_at=time.time(),
        )

        def report_progress(current_page: int, total_pages: int) -> None:
            update_job(
                job,
                phase=(
                    "MinerU cloud is parsing pages"
                    if job.ocr_engine == "mineru"
                    else "Recognizing scanned pages"
                ),
                current_page=current_page,
                total_pages=total_pages,
            )

        result = convert_path(
            job.input_path,
            ocr_engine=job.ocr_engine,
            tesseract_languages=job.tesseract_languages,
            progress_callback=report_progress,
            cancel_event=job.cancel_event,
            mineru_api_token=job.mineru_api_token,
        )
        if job.cancel_event.is_set():
            raise ConversionCancelled("Conversion cancelled")

        update_job(job, phase="Preparing Markdown")
        output_path = UPLOAD_DIR / job.output_name
        output_path.write_text(result.markdown + "\n", encoding="utf-8")
        update_job(
            job,
            status="completed",
            phase="Markdown ready",
            finished_at=time.time(),
            mime_type=result.mime_type,
            used_ocr_engine=result.ocr_engine,
            content_preview=(
                result.markdown[:800] + "…"
                if len(result.markdown) > 800
                else result.markdown
            ),
        )
    except ConversionCancelled:
        update_job(
            job,
            status="cancelled",
            phase="Conversion cancelled",
            finished_at=time.time(),
        )
    except Exception as error:
        app.logger.exception("Background conversion failed")
        update_job(
            job,
            status="failed",
            phase="Conversion failed",
            error=str(error),
            finished_at=time.time(),
        )
    finally:
        job.mineru_api_token = None
        if lock_acquired:
            conversion_lock.release()
        job.input_path.unlink(missing_ok=True)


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


@app.post("/api/jobs")
def create_conversion_job():
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return jsonify({"error": "Choose a file first."}), 400
    if not allowed_file(uploaded.filename):
        return jsonify({"error": "This file type is not supported."}), 400

    engine = request.form.get("ocr_engine", "auto").lower()
    if engine not in OCR_ENGINES:
        return jsonify({"error": "Unknown OCR engine."}), 400
    if engine == "mineru":
        mineru_api_token = request.form.get("mineru_api_token", "").strip()
        if not mineru_api_token and get_mineru_token() is None:
            return jsonify({"error": "MinerU API token is not configured."}), 503
        if request.form.get("cloud_consent") != "yes":
            return jsonify(
                {"error": "Confirm that this file may be uploaded to MinerU."}
            ), 400
    try:
        tesseract_languages = normalize_tesseract_languages(
            request.form.get("tesseract_languages")
        )
    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    safe_name = sanitize_uploaded_name(uploaded.filename)
    job_id = str(uuid.uuid4())
    input_path = UPLOAD_DIR / f"{job_id}_{safe_name}"
    try:
        uploaded.save(input_path)
        if input_path.stat().st_size > MAX_FILE_SIZE_BYTES:
            input_path.unlink(missing_ok=True)
            return jsonify(
                {"error": f"File exceeds the {MAX_FILE_SIZE_MB} MB limit."}
            ), 413

        job = ConversionJob(
            id=job_id,
            input_path=input_path,
            output_name=f"{job_id}_{Path(safe_name).stem}_converted.md",
            ocr_engine=engine,
            tesseract_languages=tesseract_languages,
            mineru_api_token=(
                request.form.get("mineru_api_token", "").strip() or None
            ),
        )
        with jobs_lock:
            conversion_jobs[job_id] = job
        Thread(
            target=run_conversion_job,
            args=(job,),
            daemon=True,
            name=f"conversion-{job_id[:8]}",
        ).start()
        return jsonify(job_payload(job)), 202
    except Exception:
        input_path.unlink(missing_ok=True)
        raise


@app.get("/api/jobs/<job_id>")
def conversion_job_status(job_id: str):
    with jobs_lock:
        job = conversion_jobs.get(job_id)
    if job is None:
        return jsonify({"error": "Conversion job not found."}), 404
    return jsonify(job_payload(job))


@app.delete("/api/jobs/<job_id>")
def cancel_conversion_job(job_id: str):
    with jobs_lock:
        job = conversion_jobs.get(job_id)
        if job is None:
            return jsonify({"error": "Conversion job not found."}), 404
        if job.status not in {"completed", "failed", "cancelled"}:
            job.cancel_event.set()
            job.status = "cancelling"
            job.phase = "Stopping after the current page"
    return jsonify(job_payload(job))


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
        if engine == "mineru":
            mineru_api_token = request.form.get("mineru_api_token", "").strip()
            if not mineru_api_token and get_mineru_token() is None:
                return jsonify({"error": "MinerU API token is not configured."}), 503
            if request.form.get("cloud_consent") != "yes":
                return jsonify(
                    {"error": "Confirm that this file may be uploaded to MinerU."}
                ), 400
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
            mineru_api_token=(
                request.form.get("mineru_api_token", "").strip() or None
            ),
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
    with jobs_lock:
        stale_job_ids = [
            job_id
            for job_id, job in conversion_jobs.items()
            if job.finished_at is not None and job.finished_at < cutoff
        ]
        for job_id in stale_job_ids:
            del conversion_jobs[job_id]
    return jsonify({"success": True, "removed": removed})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5001")), debug=False)
