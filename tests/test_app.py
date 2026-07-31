import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import (
    ConversionJob,
    app,
    conversion_jobs,
    sanitize_uploaded_name,
)
from converter_service import ConversionOutput


class AppTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.temp_directory = tempfile.TemporaryDirectory()
        self.upload_patch = patch(
            "app.UPLOAD_DIR",
            Path(self.temp_directory.name),
        )
        self.upload_patch.start()
        conversion_jobs.clear()
        self.client = app.test_client()

    def tearDown(self):
        conversion_jobs.clear()
        self.upload_patch.stop()
        self.temp_directory.cleanup()

    @patch("app.get_ocr_capabilities", side_effect=AssertionError("must stay lazy"))
    def test_index_health_and_ready_do_not_probe_ocr(self, _capabilities):
        index = self.client.get("/")
        self.assertEqual(index.status_code, 200)
        self.assertIn("正在后台检测 OCR 引擎", index.get_data(as_text=True))

        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")

        ready = self.client.get("/ready")
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.get_json()["status"], "ready")

    def test_text_upload(self):
        response = self.client.post(
            "/convert",
            data={"file": (io.BytesIO(b"hello webui"), "hello.txt")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("hello webui", response.get_json()["content_preview"])

    def test_text_upload_with_non_ascii_filename(self):
        # Regression: ``werkzeug.utils.secure_filename('中文文件.txt')`` returns
        # ``'txt'``, which dropped the original suffix and made
        # ``MarkItDown.convert`` raise ``Unsupported file type: (none)`` and
        # surface a 500 to the user. The conversion must succeed and the
        # downloaded Markdown must contain the original payload.
        response = self.client.post(
            "/convert",
            data={"file": (io.BytesIO(b"chinese filename content"), "中文文件.txt")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertIn("chinese filename content", body["content_preview"])
        download = self.client.get(body["download_url"])
        self.assertEqual(download.status_code, 200)
        self.assertIn("chinese filename content", download.get_data(as_text=True))
        download.close()

    def test_download_rejects_non_ascii_filename(self):
        # Regression: ``secure_filename`` collapses all-non-ASCII input to the
        # empty string, which compared equal to itself bypassed the
        # ``safe_name != filename`` check. The endpoint should always 404 when
        # it cannot produce a non-empty safe name that matches the request.
        response = self.client.get("/download/中文文件.txt")
        self.assertEqual(response.status_code, 404)

    def test_sanitize_uploaded_name_preserves_extension(self):
        self.assertEqual(sanitize_uploaded_name("中文文件.txt"), "file.txt")
        self.assertEqual(sanitize_uploaded_name("中文文件.PDF"), "file.pdf")
        self.assertEqual(sanitize_uploaded_name("normal.txt"), "normal.txt")
        self.assertEqual(sanitize_uploaded_name("../../etc/passwd"), "etc_passwd")
        # Unknown extension should fall back to the legacy secure_filename path.
        self.assertEqual(sanitize_uploaded_name("notes"), "notes")

    def test_rejects_invalid_tesseract_language_selection(self):
        response = self.client.post(
            "/convert",
            data={
                "file": (io.BytesIO(b"hello"), "hello.txt"),
                "tesseract_languages": "../../bad model",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Invalid Tesseract language", response.get_json()["error"])

    @patch("app.get_mineru_token", return_value=None)
    def test_mineru_requires_user_token_or_local_configuration(self, _token):
        response = self.client.post(
            "/convert",
            data={
                "file": (io.BytesIO(b"image"), "scan.png"),
                "ocr_engine": "mineru",
                "cloud_consent": "yes",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 503)
        self.assertIn("token", response.get_json()["error"].lower())

    @patch("app.convert_path")
    @patch("app.get_mineru_token", return_value=None)
    def test_mineru_accepts_one_time_token_without_returning_it(
        self,
        _configured_token,
        convert,
    ):
        convert.return_value = ConversionOutput(
            markdown="# cloud",
            source_path="/tmp/scan.png",
            mime_type="image/png",
            ocr_engine="MinerU Cloud (vlm)",
        )
        response = self.client.post(
            "/convert",
            data={
                "file": (io.BytesIO(b"image"), "scan.png"),
                "ocr_engine": "mineru",
                "cloud_consent": "yes",
                "mineru_api_token": "temporary-test-token",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("temporary-test-token", response.get_data(as_text=True))
        self.assertEqual(
            convert.call_args.kwargs["mineru_api_token"],
            "temporary-test-token",
        )

    @patch("app.convert_path")
    @patch("app.Thread")
    def test_background_job_reports_page_progress(
        self,
        thread_class,
        convert,
    ):
        class ImmediateThread:
            def __init__(self, target, args, **_kwargs):
                self.target = target
                self.args = args

            def start(self):
                self.target(*self.args)

        thread_class.side_effect = ImmediateThread

        def convert_with_progress(
            _path,
            *,
            progress_callback,
            **_kwargs,
        ):
            progress_callback(0, 3)
            progress_callback(1, 3)
            return ConversionOutput(
                markdown="page one",
                source_path="/tmp/scan.pdf",
                mime_type="application/pdf",
                ocr_engine="Tesseract (chi_sim+eng)",
            )

        convert.side_effect = convert_with_progress
        response = self.client.post(
            "/api/jobs",
            data={"file": (io.BytesIO(b"%PDF fixture"), "scan.pdf")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 202)
        body = response.get_json()
        self.assertEqual(body["status"], "completed")
        self.assertEqual(body["current_page"], 1)
        self.assertEqual(body["total_pages"], 3)
        self.assertEqual(body["progress"], 33)
        self.assertIn("download_url", body)
        self.assertEqual(body["content_preview"], "page one")

    def test_cancel_job_sets_cancellation_event(self):
        input_path = Path(self.temp_directory.name) / "queued.pdf"
        input_path.write_bytes(b"%PDF fixture")
        job = ConversionJob(
            id="job-1",
            input_path=input_path,
            output_name="job-1.md",
            ocr_engine="auto",
            tesseract_languages="chi_sim+eng",
        )
        conversion_jobs[job.id] = job

        response = self.client.delete("/api/jobs/job-1")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "cancelling")
        self.assertTrue(job.cancel_event.is_set())


if __name__ == "__main__":
    unittest.main()
