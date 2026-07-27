import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import pymupdf

from pdf_ocr import ocr_scanned_pdf


class PdfOcrTests(unittest.TestCase):
    def test_ocr_pages_are_delimited_and_temp_images_are_removed(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "scan.pdf"
            document = pymupdf.open()
            document.new_page()
            document.new_page()
            document.save(source)
            document.close()

            converter = MagicMock()
            converter.convert_path.side_effect = ["第一页正文", "第二页正文"]
            converter.last_engine = "Tesseract (chi_sim+eng)"
            with patch(
                "pdf_ocr.LocalOcrImageConverter",
                return_value=converter,
            ) as converter_class:
                markdown, engine = ocr_scanned_pdf(
                    source,
                    ocr_engine="tesseract",
                    tesseract_languages="chi_tra+eng",
                )

            converter_class.assert_called_once_with(
                engine="tesseract",
                tesseract_languages="chi_tra+eng",
            )
            self.assertIn("## 第 1 页\n\n第一页正文", markdown)
            self.assertIn("## 第 2 页\n\n第二页正文", markdown)
            self.assertEqual(engine, "Tesseract (chi_sim+eng)")
            self.assertEqual(list(Path(directory).iterdir()), [source])


if __name__ == "__main__":
    unittest.main()
