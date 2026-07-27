import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import MagicMock, patch

import pymupdf

from pdf_ocr import ConversionCancelled, ocr_scanned_pdf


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
            progress = []
            with patch(
                "pdf_ocr.LocalOcrImageConverter",
                return_value=converter,
            ) as converter_class:
                markdown, engine = ocr_scanned_pdf(
                    source,
                    ocr_engine="tesseract",
                    tesseract_languages="chi_tra+eng",
                    progress_callback=lambda current, total: progress.append(
                        (current, total)
                    ),
                )

            converter_class.assert_called_once_with(
                engine="tesseract",
                tesseract_languages="chi_tra+eng",
            )
            self.assertIn("## 第 1 页\n\n第一页正文", markdown)
            self.assertIn("## 第 2 页\n\n第二页正文", markdown)
            self.assertEqual(engine, "Tesseract (chi_sim+eng)")
            self.assertEqual(progress, [(0, 2), (1, 2), (2, 2)])
            self.assertEqual(list(Path(directory).iterdir()), [source])

    def test_cancellation_stops_between_pages_and_cleans_temp_images(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "scan.pdf"
            document = pymupdf.open()
            document.new_page()
            document.new_page()
            document.save(source)
            document.close()

            cancel_event = Event()
            converter = MagicMock()
            converter.convert_path.return_value = "第一页正文"

            def cancel_after_first_page(current, _total):
                if current == 1:
                    cancel_event.set()

            with patch("pdf_ocr.LocalOcrImageConverter", return_value=converter):
                with self.assertRaises(ConversionCancelled):
                    ocr_scanned_pdf(
                        source,
                        ocr_engine="tesseract",
                        progress_callback=cancel_after_first_page,
                        cancel_event=cancel_event,
                    )

            converter.convert_path.assert_called_once()
            self.assertEqual(list(Path(directory).iterdir()), [source])


if __name__ == "__main__":
    unittest.main()
