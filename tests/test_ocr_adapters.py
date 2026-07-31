import unittest
from unittest.mock import patch

from engines.base import EngineError
from engines.registry import create_ocr_adapter


class OcrAdapterTests(unittest.TestCase):
    @patch("local_ocr._run_tesseract", return_value="recognized")
    def test_tesseract_adapter_normalizes_public_result(self, run):
        adapter = create_ocr_adapter("tesseract", "chi_sim+eng")
        self.assertEqual(adapter.convert_image("/tmp/page.png"), "recognized")
        run.assert_called_once_with("/tmp/page.png", "chi_sim+eng")

    @patch("local_ocr._run_unlimited_ocr", side_effect=RuntimeError("model failed"))
    def test_engine_errors_expose_engine_key(self, _run):
        adapter = create_ocr_adapter("unlimited", "eng")
        with self.assertRaises(EngineError) as caught:
            adapter.convert_image("/tmp/page.png")
        self.assertEqual(caught.exception.engine, "unlimited")


if __name__ == "__main__":
    unittest.main()
