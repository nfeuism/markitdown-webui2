import io
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from batch_service import BatchManager, UploadItem, unique_markdown_name
from converter_service import ConversionOutput
from history_store import HistoryStore


class BatchServiceTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.history = HistoryStore(root / "history.sqlite3")
        self.manager = BatchManager(root / "batches", self.history)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def wait_for_batch(self, batch_id):
        deadline = time.time() + 3
        while time.time() < deadline:
            batch = self.history.get_batch(batch_id)
            if batch["status"] in {
                "completed",
                "completed_with_errors",
                "failed",
                "cancelled",
            }:
                return batch
            time.sleep(0.02)
        self.fail("Batch did not finish")

    @patch("batch_service.convert_path")
    def test_batch_keeps_basenames_and_creates_zip_and_combined_markdown(self, convert):
        convert.side_effect = lambda path, **_kwargs: ConversionOutput(
            markdown=f"# {Path(path).read_text(encoding='utf-8')}",
            source_path=str(path),
            mime_type="text/plain",
            ocr_engine=None,
        )
        batch_id = self.manager.create(
            [
                UploadItem("甲.txt", io.BytesIO("第一份".encode())),
                UploadItem("乙.txt", io.BytesIO("第二份".encode())),
            ],
            ocr_engine="auto",
            tesseract_languages="chi_sim+eng",
            merge_requested=True,
        )
        batch = self.wait_for_batch(batch_id)
        self.assertEqual(batch["status"], "completed")
        self.assertEqual([job["output_name"] for job in batch["jobs"]], ["甲.md", "乙.md"])
        self.assertTrue(Path(batch["merged_path"]).is_file())
        merged = Path(batch["merged_path"]).read_text(encoding="utf-8")
        self.assertIn("甲.txt", merged)
        self.assertIn("<!-- source: 甲.txt -->", merged)
        with zipfile.ZipFile(batch["archive_path"]) as archive:
            self.assertEqual(
                set(archive.namelist()),
                {"甲.md", "乙.md", "manifest.json"},
            )

    @patch("batch_service.convert_path")
    def test_partial_failure_is_retained_and_success_is_downloadable(self, convert):
        convert.side_effect = [
            ConversionOutput("# ok", "/tmp/a", "text/plain", None),
            RuntimeError("broken source"),
        ]
        batch_id = self.manager.create(
            [
                UploadItem("ok.txt", io.BytesIO(b"ok")),
                UploadItem("bad.txt", io.BytesIO(b"bad")),
            ],
            ocr_engine="auto",
            tesseract_languages="eng",
            merge_requested=False,
        )
        batch = self.wait_for_batch(batch_id)
        self.assertEqual(batch["status"], "completed_with_errors")
        self.assertEqual(batch["completed_files"], 1)
        self.assertEqual(batch["failed_files"], 1)
        self.assertTrue(Path(batch["archive_path"]).is_file())

    def test_upload_limits_and_windows_filename_safety(self):
        with self.assertRaisesRegex(ValueError, "per-file"):
            self.manager.create(
                [UploadItem("large.txt", io.BytesIO(b"12345"))],
                ocr_engine="auto",
                tesseract_languages="eng",
                merge_requested=False,
                max_file_size_bytes=4,
            )
        used = set()
        self.assertEqual(unique_markdown_name('report:final?.pdf', used), "report_final_.md")
        self.assertEqual(unique_markdown_name('report:final?.docx', used), "report_final_ (2).md")


if __name__ == "__main__":
    unittest.main()
