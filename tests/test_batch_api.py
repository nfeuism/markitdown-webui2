import io
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import unquote
from unittest.mock import patch

import app as app_module
from batch_service import BatchManager
from converter_service import ConversionOutput
from history_store import HistoryStore


class BatchApiTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.history = HistoryStore(root / "history.sqlite3")
        self.manager = BatchManager(root / "batches", self.history)
        self.patches = [
            patch("app.HISTORY_STORE", self.history),
            patch("app.BATCH_MANAGER", self.manager),
            patch("app.BATCH_ROOT", root / "batches"),
        ]
        for active_patch in self.patches:
            active_patch.start()
        app_module.app.config.update(TESTING=True)
        self.client = app_module.app.test_client()

    def tearDown(self):
        for active_patch in reversed(self.patches):
            active_patch.stop()
        self.temporary_directory.cleanup()

    def wait(self, batch_id):
        deadline = time.time() + 3
        while time.time() < deadline:
            response = self.client.get(f"/api/batches/{batch_id}")
            body = response.get_json()
            if body["status"] in {
                "completed",
                "completed_with_errors",
                "failed",
                "cancelled",
            }:
                return body
            time.sleep(0.02)
        self.fail("Batch did not finish")

    @patch("batch_service.convert_path")
    def test_batch_api_downloads_same_name_and_lists_history(self, convert):
        convert.return_value = ConversionOutput(
            markdown="# converted",
            source_path="/tmp/source",
            mime_type="text/plain",
            ocr_engine=None,
        )
        response = self.client.post(
            "/api/batches",
            data={
                "files": [
                    (io.BytesIO(b"alpha"), "原文件.txt"),
                    (io.BytesIO(b"beta"), "second.txt"),
                ],
                "merge_files": "yes",
                "ocr_engine": "auto",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 202, response.get_json())
        batch = self.wait(response.get_json()["id"])
        self.assertEqual(batch["jobs"][0]["output_name"], "原文件.md")
        download = self.client.get(batch["jobs"][0]["download_url"])
        self.assertEqual(download.status_code, 200)
        self.assertIn(
            "原文件.md",
            unquote(download.headers["Content-Disposition"]),
        )
        download.close()
        archive = self.client.get(batch["archive_url"])
        merged = self.client.get(batch["merged_url"])
        self.assertEqual(archive.status_code, 200)
        self.assertEqual(merged.status_code, 200)
        archive.close()
        merged.close()
        history = self.client.get("/api/history").get_json()["batches"]
        self.assertEqual(history[0]["id"], batch["id"])

    def test_batch_api_rejects_unsupported_file(self):
        response = self.client.post(
            "/api/batches",
            data={"files": (io.BytesIO(b"x"), "payload.exe")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
