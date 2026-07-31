"""SQLite-backed conversion history with explicit schema migrations."""

from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA_VERSION = 1


class HistoryStore:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path).expanduser().resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.migrate()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def migrate(self) -> None:
        with self._lock, self._connect() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version < 1:
                connection.executescript(
                    """
                    CREATE TABLE batches (
                        id TEXT PRIMARY KEY,
                        created_at REAL NOT NULL,
                        updated_at REAL NOT NULL,
                        status TEXT NOT NULL,
                        ocr_engine TEXT NOT NULL,
                        tesseract_languages TEXT NOT NULL,
                        merge_requested INTEGER NOT NULL DEFAULT 0,
                        archive_path TEXT,
                        merged_path TEXT,
                        total_files INTEGER NOT NULL DEFAULT 0,
                        completed_files INTEGER NOT NULL DEFAULT 0,
                        failed_files INTEGER NOT NULL DEFAULT 0,
                        cancelled_files INTEGER NOT NULL DEFAULT 0
                    );
                    CREATE TABLE jobs (
                        id TEXT PRIMARY KEY,
                        batch_id TEXT NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
                        source_name TEXT NOT NULL,
                        source_path TEXT NOT NULL,
                        output_name TEXT NOT NULL,
                        output_path TEXT,
                        status TEXT NOT NULL,
                        phase TEXT NOT NULL,
                        current_page INTEGER NOT NULL DEFAULT 0,
                        total_pages INTEGER NOT NULL DEFAULT 0,
                        mime_type TEXT,
                        used_engine TEXT,
                        error TEXT,
                        retry_of TEXT,
                        created_at REAL NOT NULL,
                        started_at REAL,
                        finished_at REAL
                    );
                    CREATE INDEX jobs_batch_idx ON jobs(batch_id, created_at);
                    CREATE INDEX batches_created_idx ON batches(created_at DESC);
                    """
                )
                connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def create_batch(self, values: dict[str, Any]) -> None:
        now = time.time()
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO batches (
                    id, created_at, updated_at, status, ocr_engine,
                    tesseract_languages, merge_requested, total_files
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    values["id"],
                    values.get("created_at", now),
                    now,
                    values.get("status", "queued"),
                    values["ocr_engine"],
                    values["tesseract_languages"],
                    int(bool(values.get("merge_requested"))),
                    values.get("total_files", 0),
                ),
            )

    def create_job(self, values: dict[str, Any]) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO jobs (
                    id, batch_id, source_name, source_path, output_name,
                    status, phase, retry_of, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    values["id"],
                    values["batch_id"],
                    values["source_name"],
                    values["source_path"],
                    values["output_name"],
                    values.get("status", "queued"),
                    values.get("phase", "Waiting to start"),
                    values.get("retry_of"),
                    values.get("created_at", time.time()),
                ),
            )

    def update_batch(self, batch_id: str, **changes: Any) -> None:
        if not changes:
            return
        changes["updated_at"] = time.time()
        columns = ", ".join(f"{key} = ?" for key in changes)
        with self._lock, self._connect() as connection:
            connection.execute(
                f"UPDATE batches SET {columns} WHERE id = ?",
                (*changes.values(), batch_id),
            )

    def update_job(self, job_id: str, **changes: Any) -> None:
        if not changes:
            return
        columns = ", ".join(f"{key} = ?" for key in changes)
        with self._lock, self._connect() as connection:
            connection.execute(
                f"UPDATE jobs SET {columns} WHERE id = ?",
                (*changes.values(), job_id),
            )

    def _batch_payload(
        self,
        connection: sqlite3.Connection,
        row: sqlite3.Row,
        *,
        include_jobs: bool,
    ) -> dict[str, Any]:
        payload = dict(row)
        payload["merge_requested"] = bool(payload["merge_requested"])
        if include_jobs:
            jobs = connection.execute(
                "SELECT * FROM jobs WHERE batch_id = ? ORDER BY created_at, id",
                (row["id"],),
            ).fetchall()
            payload["jobs"] = [dict(job) for job in jobs]
        return payload

    def get_batch(self, batch_id: str, *, include_jobs: bool = True) -> dict | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM batches WHERE id = ?",
                (batch_id,),
            ).fetchone()
            return (
                self._batch_payload(connection, row, include_jobs=include_jobs)
                if row
                else None
            )

    def list_batches(self, *, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 200))
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM batches ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [
                self._batch_payload(connection, row, include_jobs=True)
                for row in rows
            ]

    def get_job(self, job_id: str) -> dict | None:
        with self._lock, self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM jobs WHERE id = ?",
                (job_id,),
            ).fetchone()
            return dict(row) if row else None

    def delete_batch(self, batch_id: str) -> None:
        with self._lock, self._connect() as connection:
            connection.execute("DELETE FROM batches WHERE id = ?", (batch_id,))

    def stale_batches(self, cutoff: float) -> list[dict[str, Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM batches WHERE updated_at < ?",
                (cutoff,),
            ).fetchall()
            return [dict(row) for row in rows]


__all__ = ["HistoryStore", "SCHEMA_VERSION"]
