import io
import unittest

from app import app, sanitize_uploaded_name


class AppTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")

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


if __name__ == "__main__":
    unittest.main()
