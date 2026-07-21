import tempfile
import unittest
from pathlib import Path

from converter_service import convert_path, is_supported


class ConverterServiceTests(unittest.TestCase):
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