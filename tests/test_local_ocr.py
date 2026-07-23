import unittest
from unittest.mock import patch

from local_ocr import LocalOcrImageConverter, clean_unlimited_output


class LocalOcrTests(unittest.TestCase):
    def test_cleans_byte_level_tokens_and_grounding_boxes(self):
        raw = (
            "Ċ<|det|>titleĠ[47,Ġ92,Ġ403,Ġ214]<|/det|>"
            "æľ¬åľ°OCRæµĭè¯ķ"
        )
        self.assertEqual(clean_unlimited_output(raw), "# 本地OCR测试")

    def test_decodes_chinese_byte_tokens_without_space_or_newline_markers(self):
        self.assertEqual(
            clean_unlimited_output("æľ¬åľ°OCRæµĭè¯ķ"),
            "本地OCR测试",
        )

    def test_preserves_already_decoded_multilingual_text(self):
        text = "中文 OCR — café déjà vu"
        self.assertEqual(clean_unlimited_output(text), text)

    def test_auto_falls_back_to_tesseract(self):
        converter = LocalOcrImageConverter(engine="auto")
        with patch("local_ocr._mlx_supported", return_value=False):
            with patch("local_ocr._rapidocr_cuda_available", return_value=False):
                with patch("local_ocr._rapidocr_available", return_value=False):
                    with patch("local_ocr.shutil.which", return_value="tesseract"):
                        with patch(
                            "local_ocr._run_tesseract", return_value="fallback text"
                        ):
                            self.assertEqual(
                                converter._convert_path("image.png"), "fallback text"
                            )
        self.assertEqual(converter.last_engine, "Tesseract fallback")

    def test_auto_falls_back_from_cuda_to_rapidocr_cpu(self):
        converter = LocalOcrImageConverter(engine="auto")

        def run_rapidocr(_path, *, use_cuda):
            if use_cuda:
                raise RuntimeError("CUDA failed")
            return "CPU text"

        with patch("local_ocr._mlx_supported", return_value=False):
            with patch("local_ocr._rapidocr_cuda_available", return_value=True):
                with patch("local_ocr._rapidocr_available", return_value=True):
                    with patch("local_ocr._run_rapidocr", side_effect=run_rapidocr):
                        self.assertEqual(
                            converter._convert_path("image.png"), "CPU text"
                        )
        self.assertEqual(
            converter.last_engine, "RapidOCR PP-OCRv6 Small (CPU fallback)"
        )

    def test_explicit_rapidocr_gpu(self):
        converter = LocalOcrImageConverter(engine="rapidocr-gpu")
        with patch("local_ocr._run_rapidocr", return_value="GPU text") as runner:
            self.assertEqual(converter._convert_path("image.png"), "GPU text")
        runner.assert_called_once_with("image.png", use_cuda=True)
        self.assertIn("NVIDIA CUDA", converter.last_engine)

    def test_rejects_unknown_engine(self):
        with self.assertRaises(ValueError):
            LocalOcrImageConverter(engine="unknown")


if __name__ == "__main__":
    unittest.main()
