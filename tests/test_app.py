import io
import unittest

from app import app, safe_upload_name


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

    def test_safe_upload_name_preserves_chinese_pdf_extension(self):
        safe_name = safe_upload_name("入党材料_使用说明.pdf")
        self.assertTrue(safe_name.endswith(".pdf"))
        self.assertEqual(safe_name, "upload.pdf")


if __name__ == "__main__":
    unittest.main()
