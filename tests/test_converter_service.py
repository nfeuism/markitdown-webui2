import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from converter_service import convert_path, is_supported


class ConverterServiceTests(unittest.TestCase):
    @patch("converter_service.convert_with_mineru")
    def test_mineru_engine_routes_directly_to_cloud(self, mineru):
        mineru.return_value = ("# cloud result", "MinerU Cloud (vlm)")
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "scan.png"
            source.write_bytes(b"image fixture")
            result = convert_path(
                source,
                ocr_engine="mineru",
                mineru_api_token="temporary-token",
            )
        mineru.assert_called_once_with(
            source.resolve(),
            progress_callback=None,
            cancel_event=None,
            api_token="temporary-token",
        )
        self.assertEqual(result.markdown, "# cloud result")
        self.assertEqual(result.ocr_engine, "MinerU Cloud (vlm)")

    def test_converts_plain_text(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "notes.txt"
            source.write_text("hello from markitdown", encoding="utf-8")
            result = convert_path(source)
        self.assertIn("hello from markitdown", result.markdown)
        self.assertIsNone(result.ocr_engine)

    def test_supported_extensions(self):
        self.assertTrue(is_supported("scan.png"))
        self.assertTrue(is_supported("report.pdf"))
        self.assertFalse(is_supported("archive.exe"))

    @patch("converter_service.LocalOcrImageConverter")
    @patch("converter_service.MarkItDown")
    def test_image_uses_selected_tesseract_languages(
        self,
        markitdown_class,
        converter_class,
    ):
        converter = MagicMock()
        converter.last_engine = None
        converter_class.return_value = converter
        markitdown = MagicMock()
        markitdown_class.return_value = markitdown

        def convert_image(_path):
            converter.last_engine = "Tesseract (jpn+eng)"
            return SimpleNamespace(text_content="画像の本文")

        markitdown.convert.side_effect = convert_image

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "scan.png"
            source.write_bytes(b"image fixture")
            result = convert_path(
                source,
                ocr_engine="tesseract",
                tesseract_languages="jpn+eng",
            )

        converter_class.assert_called_once_with(
            engine="tesseract",
            tesseract_languages="jpn+eng",
        )
        self.assertEqual(result.markdown, "画像の本文")
        self.assertEqual(result.ocr_engine, "Tesseract (jpn+eng)")

    @patch("converter_service.ocr_scanned_pdf")
    @patch("converter_service.MarkItDown")
    def test_empty_pdf_falls_back_to_ocr(self, markitdown_class, pdf_ocr):
        markitdown = MagicMock()
        markitdown.convert.return_value = SimpleNamespace(text_content="  ")
        markitdown_class.return_value = markitdown
        pdf_ocr.return_value = (
            "## 第 1 页\n\n扫描件正文",
            "Tesseract (chi_sim+eng)",
        )

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "scan.pdf"
            source.write_bytes(b"%PDF test fixture")
            result = convert_path(source)

        pdf_ocr.assert_called_once_with(
            source.resolve(),
            ocr_engine="auto",
            tesseract_languages=None,
            progress_callback=None,
            cancel_event=None,
        )
        self.assertIn("扫描件正文", result.markdown)
        self.assertEqual(result.ocr_engine, "Tesseract (chi_sim+eng)")

    @patch("converter_service.ocr_scanned_pdf")
    @patch("converter_service.MarkItDown")
    def test_text_pdf_does_not_run_ocr(self, markitdown_class, pdf_ocr):
        markitdown = MagicMock()
        markitdown.convert.return_value = SimpleNamespace(text_content="PDF text")
        markitdown_class.return_value = markitdown

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "text.pdf"
            source.write_bytes(b"%PDF test fixture")
            result = convert_path(source)

        pdf_ocr.assert_not_called()
        self.assertEqual(result.markdown, "PDF text")
        self.assertIsNone(result.ocr_engine)

    def test_empty_text_file_is_legal_input(self):
        # Regression: ``MarkItDown`` returns an empty string for a zero-byte
        # source, which is the correct outcome for a legitimately empty
        # document. The previous implementation raised
        # ``RuntimeError("Conversion returned empty Markdown")`` and the
        # WebUI surfaced it as HTTP 500 to the user.
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "blank.txt"
            source.write_bytes(b"")
            result = convert_path(source)
        self.assertEqual(result.markdown, "")
        self.assertIsNone(result.ocr_engine)

    def test_empty_html_file_is_legal_input(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "blank.html"
            source.write_bytes(b"")
            result = convert_path(source)
        self.assertEqual(result.markdown, "")

if __name__ == "__main__":
    unittest.main()
