"""Sequential batch conversion, archive creation, retries, and comparisons."""

from __future__ import annotations

import difflib
import json
import shutil
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from converter_service import convert_path
from history_store import HistoryStore
from pdf_ocr import ConversionCancelled


def safe_display_name(filename: str) -> str:
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    name = "".join(character for character in name if ord(character) >= 32)
    return name[:240] or "file"


def unique_markdown_name(source_name: str, used: set[str]) -> str:
    stem = Path(source_name).stem.strip() or "file"
    # Keep the source basename whenever possible, but replace characters that
    # Windows does not allow in downloaded filenames.
    stem = "".join("_" if character in '<>:"/\\|?*' else character for character in stem)
    stem = stem.rstrip(". ") or "file"
    candidate = f"{stem}.md"
    index = 2
    while candidate.casefold() in used:
        candidate = f"{stem} ({index}).md"
        index += 1
    used.add(candidate.casefold())
    return candidate


@dataclass
class UploadItem:
    filename: str
    stream: BinaryIO


class BatchManager:
    def __init__(self, root: str | Path, history: HistoryStore):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.history = history
        self._events: dict[str, threading.Event] = {}
        self._events_lock = threading.Lock()
        self._worker_lock = threading.Lock()

    def create(
        self,
        uploads: list[UploadItem],
        *,
        ocr_engine: str,
        tesseract_languages: str,
        merge_requested: bool,
        mineru_api_token: str | None = None,
        retry_of: str | None = None,
        max_file_size_bytes: int | None = None,
        max_total_size_bytes: int | None = None,
    ) -> str:
        if not uploads:
            raise ValueError("Choose at least one file")
        batch_id = str(uuid.uuid4())
        batch_root = self.root / batch_id
        input_root = batch_root / "inputs"
        output_root = batch_root / "outputs"
        input_root.mkdir(parents=True)
        output_root.mkdir(parents=True)
        used_outputs: set[str] = set()
        jobs: list[dict] = []
        self.history.create_batch(
            {
                "id": batch_id,
                "ocr_engine": ocr_engine,
                "tesseract_languages": tesseract_languages,
                "merge_requested": merge_requested,
                "total_files": len(uploads),
            }
        )
        try:
            total_size = 0
            for upload in uploads:
                source_name = safe_display_name(upload.filename)
                job_id = str(uuid.uuid4())
                extension = Path(source_name).suffix.lower()
                source_path = input_root / f"{job_id}{extension}"
                file_size = 0
                with source_path.open("wb") as destination:
                    while chunk := upload.stream.read(1024 * 1024):
                        file_size += len(chunk)
                        total_size += len(chunk)
                        if max_file_size_bytes and file_size > max_file_size_bytes:
                            raise ValueError(
                                f"{source_name} exceeds the per-file upload limit"
                            )
                        if max_total_size_bytes and total_size > max_total_size_bytes:
                            raise ValueError("The batch exceeds the total upload limit")
                        destination.write(chunk)
                output_name = unique_markdown_name(source_name, used_outputs)
                job = {
                    "id": job_id,
                    "batch_id": batch_id,
                    "source_name": source_name,
                    "source_path": str(source_path),
                    "output_name": output_name,
                    "retry_of": retry_of,
                }
                self.history.create_job(job)
                jobs.append(job)
        except Exception:
            shutil.rmtree(batch_root, ignore_errors=True)
            self.history.delete_batch(batch_id)
            raise

        cancel_event = threading.Event()
        with self._events_lock:
            self._events[batch_id] = cancel_event
        thread = threading.Thread(
            target=self._run,
            args=(
                batch_id,
                jobs,
                output_root,
                ocr_engine,
                tesseract_languages,
                merge_requested,
                mineru_api_token,
                cancel_event,
            ),
            daemon=True,
            name=f"batch-{batch_id[:8]}",
        )
        thread.start()
        return batch_id

    def _run(
        self,
        batch_id: str,
        jobs: list[dict],
        output_root: Path,
        ocr_engine: str,
        tesseract_languages: str,
        merge_requested: bool,
        mineru_api_token: str | None,
        cancel_event: threading.Event,
    ) -> None:
        completed = failed = cancelled = 0
        fatal_error: str | None = None
        self.history.update_batch(batch_id, status="running")
        try:
            with self._worker_lock:
                for index, job in enumerate(jobs):
                    if cancel_event.is_set():
                        for pending in jobs[index:]:
                            self.history.update_job(
                                pending["id"],
                                status="cancelled",
                                phase="Conversion cancelled",
                                finished_at=time.time(),
                            )
                            cancelled += 1
                        break
                    started = time.time()
                    self.history.update_job(
                        job["id"],
                        status="running",
                        phase="Reading document",
                        started_at=started,
                    )

                    def progress(current: int, total: int, job_id=job["id"]) -> None:
                        self.history.update_job(
                            job_id,
                            phase="Recognizing pages",
                            current_page=current,
                            total_pages=total,
                        )

                    try:
                        result = convert_path(
                            job["source_path"],
                            ocr_engine=ocr_engine,
                            tesseract_languages=tesseract_languages,
                            progress_callback=progress,
                            cancel_event=cancel_event,
                            mineru_api_token=mineru_api_token,
                        )
                        output_path = output_root / job["output_name"]
                        output_path.write_text(result.markdown + "\n", encoding="utf-8")
                        self.history.update_job(
                            job["id"],
                            status="completed",
                            phase="Markdown ready",
                            output_path=str(output_path),
                            mime_type=result.mime_type,
                            used_engine=result.ocr_engine,
                            finished_at=time.time(),
                        )
                        completed += 1
                    except ConversionCancelled:
                        self.history.update_job(
                            job["id"],
                            status="cancelled",
                            phase="Conversion cancelled",
                            finished_at=time.time(),
                        )
                        cancelled += 1
                        cancel_event.set()
                    except Exception as error:
                        self.history.update_job(
                            job["id"],
                            status="failed",
                            phase="Conversion failed",
                            error=str(error),
                            finished_at=time.time(),
                        )
                        failed += 1

            batch_root = output_root.parent
            completed_jobs = [
                job
                for job in (self.history.get_batch(batch_id) or {}).get("jobs", [])
                if job["status"] == "completed" and job["output_path"]
            ]
            archive_path = self._create_archive(batch_root, completed_jobs)
            merged_path = (
                self._create_merged(batch_root, completed_jobs)
                if merge_requested and completed_jobs
                else None
            )
        except Exception as error:
            fatal_error = str(error)
            archive_path = merged_path = None
        finally:
            status = (
                "failed"
                if fatal_error
                else "cancelled"
                if cancelled and not completed and not failed
                else "completed_with_errors"
                if failed or cancelled
                else "completed"
            )
            self.history.update_batch(
                batch_id,
                status=status,
                archive_path=str(archive_path) if archive_path else None,
                merged_path=str(merged_path) if merged_path else None,
                completed_files=completed,
                failed_files=failed,
                cancelled_files=cancelled,
            )
            mineru_api_token = None
            with self._events_lock:
                self._events.pop(batch_id, None)

    def _create_archive(self, batch_root: Path, jobs: list[dict]) -> Path | None:
        if not jobs:
            return None
        archive_path = batch_root / "markdown-results.zip"
        manifest = []
        with zipfile.ZipFile(
            archive_path,
            "w",
            compression=zipfile.ZIP_DEFLATED,
        ) as archive:
            for job in jobs:
                archive.write(job["output_path"], arcname=job["output_name"])
                manifest.append(
                    {
                        "source": job["source_name"],
                        "output": job["output_name"],
                        "engine": job["used_engine"],
                        "status": job["status"],
                    }
                )
            archive.writestr(
                "manifest.json",
                json.dumps(manifest, ensure_ascii=False, indent=2),
            )
        return archive_path

    def _create_merged(self, batch_root: Path, jobs: list[dict]) -> Path:
        merged_path = batch_root / "combined.md"
        sections = [
            "---\n"
            f"generated_at: {time.strftime('%Y-%m-%dT%H:%M:%S%z')}\n"
            f"source_count: {len(jobs)}\n"
            "---"
        ]
        for job in jobs:
            text = Path(job["output_path"]).read_text(encoding="utf-8").strip()
            sections.append(
                f"# 文件：{job['source_name']}\n\n"
                f"<!-- source: {job['source_name']} -->\n\n{text}"
            )
        merged_path.write_text("\n\n---\n\n".join(sections) + "\n", encoding="utf-8")
        return merged_path

    def cancel(self, batch_id: str) -> bool:
        with self._events_lock:
            event = self._events.get(batch_id)
        if event is None:
            return False
        event.set()
        self.history.update_batch(batch_id, status="cancelling")
        return True

    def retry(
        self,
        job_id: str,
        *,
        mineru_api_token: str | None = None,
    ) -> str:
        job = self.history.get_job(job_id)
        if job is None:
            raise LookupError("History job not found")
        source_path = Path(job["source_path"])
        if not source_path.is_file():
            raise FileNotFoundError("The retained source file is no longer available")
        batch = self.history.get_batch(job["batch_id"], include_jobs=False)
        if batch is None:
            raise LookupError("History batch not found")
        source = source_path.open("rb")
        try:
            return self.create(
                [UploadItem(job["source_name"], source)],
                ocr_engine=batch["ocr_engine"],
                tesseract_languages=batch["tesseract_languages"],
                merge_requested=False,
                mineru_api_token=mineru_api_token,
                retry_of=job_id,
            )
        finally:
            source.close()

    def compare(self, left_id: str, right_id: str) -> dict:
        left = self.history.get_job(left_id)
        right = self.history.get_job(right_id)
        if not left or not right:
            raise LookupError("Comparison job not found")
        if not left["output_path"] or not right["output_path"]:
            raise ValueError("Both jobs must have Markdown output")
        left_text = Path(left["output_path"]).read_text(encoding="utf-8")
        right_text = Path(right["output_path"]).read_text(encoding="utf-8")
        difference = "\n".join(
            difflib.unified_diff(
                left_text.splitlines(),
                right_text.splitlines(),
                fromfile=left["source_name"],
                tofile=right["source_name"],
                lineterm="",
            )
        )
        return {
            "left": left,
            "right": right,
            "different": left_text != right_text,
            "diff": difference,
        }


__all__ = [
    "BatchManager",
    "UploadItem",
    "safe_display_name",
    "unique_markdown_name",
]
