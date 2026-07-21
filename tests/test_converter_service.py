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


if __name__ == "__main__":
    unittest.main()
