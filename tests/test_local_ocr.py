import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from local_ocr import (
    LocalOcrImageConverter,
    _rapidocr_available,
    _rapidocr_cuda_available,
    _repair_unlimited_processor,
    _unlimited_output_issue,
    clean_unlimited_output,
    get_tesseract_languages,
    normalize_tesseract_languages,
)


class LocalOcrTests(unittest.TestCase):
    def tearDown(self):
        get_tesseract_languages.cache_clear()

    def test_lists_installed_tesseract_languages(self):
        completed = SimpleNamespace(
            stdout=(
                'List of available languages in "/tmp/tessdata/" (3):\n'
                "chi_sim\neng\nscript/HanS\n"
            ),
            stderr="",
        )
        get_tesseract_languages.cache_clear()
        with patch("local_ocr.shutil.which", return_value="/usr/bin/tesseract"):
            with patch("local_ocr.subprocess.run", return_value=completed):
                self.assertEqual(
                    get_tesseract_languages(),
                    ("chi_sim", "eng", "script/HanS"),
                )

    def test_normalizes_tesseract_language_selection(self):
        self.assertEqual(
            normalize_tesseract_languages("chi_sim + eng + chi_sim"),
            "chi_sim+eng",
        )
        self.assertEqual(
            normalize_tesseract_languages("script/HanT+eng"),
            "script/HanT+eng",
        )
        with self.assertRaisesRegex(ValueError, "Invalid Tesseract language"):
            normalize_tesseract_languages("../../bad model")

    @patch.dict("os.environ", {"MARKITDOWN_DESKTOP": "1"})
    @patch("local_ocr.importlib.util.find_spec", return_value=object())
    def test_desktop_capability_check_does_not_import_onnx_runtime(self, _spec):
        self.assertTrue(_rapidocr_available())
        self.assertFalse(_rapidocr_cuda_available())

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

    def test_repairs_mismatched_unlimited_ocr_detokenizer(self):
        class FakeTokenizer:
            def __init__(self):
                self.backend_tokenizer = types.SimpleNamespace(decoder="spm")

            def convert_tokens_to_ids(self, _token):
                return 23922

            def decode(self, _token_ids, skip_special_tokens=False):
                return "æľ¬åľ°"

        class FakeBpeDetokenizer:
            def __init__(self, tokenizer):
                self.tokenizer = tokenizer

        byte_level_decoder = object()
        fake_mlx = types.ModuleType("mlx_vlm")
        fake_mlx_utils = types.ModuleType("mlx_vlm.tokenizer_utils")
        fake_mlx_utils.BPEStreamingDetokenizer = FakeBpeDetokenizer
        fake_tokenizers = types.ModuleType("tokenizers")
        fake_tokenizers.decoders = types.SimpleNamespace(
            ByteLevel=lambda: byte_level_decoder
        )
        processor = types.SimpleNamespace(
            tokenizer=FakeTokenizer(),
            detokenizer="spm",
        )

        with patch.dict(
            sys.modules,
            {
                "mlx_vlm": fake_mlx,
                "mlx_vlm.tokenizer_utils": fake_mlx_utils,
                "tokenizers": fake_tokenizers,
            },
        ):
            self.assertTrue(_repair_unlimited_processor(processor))

        self.assertIs(processor.tokenizer.backend_tokenizer.decoder, byte_level_decoder)
        self.assertIsInstance(processor.detokenizer, FakeBpeDetokenizer)
        self.assertIs(processor.detokenizer.tokenizer, processor.tokenizer)

    def test_detects_unlimited_ocr_placeholder_flood(self):
        self.assertIn("placeholder flood", _unlimited_output_issue("标题\n" + "□" * 30))

    def test_detects_unlimited_ocr_repeated_lines(self):
        repeated = "\n".join(["会议名称"] * 10)
        self.assertIn("repeated line", _unlimited_output_issue(repeated))

    def test_accepts_normal_unlimited_ocr_form_output(self):
        text = "\n".join(
            [
                "会议名称：沈阳市基层法律服务工作者协会第三届二次会员代表大会",
                "会议时间：2023-02-18",
                "应出席人数：109",
                "实际出席人数：101",
                "赞同人数：101",
                "反对人数：0",
                "弃权人数：0",
            ]
        )
        self.assertIsNone(_unlimited_output_issue(text))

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
        self.assertEqual(
            converter.last_engine,
            "Tesseract fallback (chi_sim+eng)",
        )

    def test_explicit_tesseract_uses_selected_languages(self):
        converter = LocalOcrImageConverter(
            engine="tesseract",
            tesseract_languages="chi_tra+eng",
        )
        with patch("local_ocr._run_tesseract", return_value="繁體內容") as runner:
            self.assertEqual(converter._convert_path("image.png"), "繁體內容")
        runner.assert_called_once_with("image.png", "chi_tra+eng")
        self.assertEqual(converter.last_engine, "Tesseract (chi_tra+eng)")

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

    def test_auto_does_not_run_experimental_unlimited_ocr(self):
        converter = LocalOcrImageConverter(engine="auto")
        with patch("local_ocr._mlx_supported", return_value=True):
            with patch("local_ocr._rapidocr_cuda_available", return_value=False):
                with patch("local_ocr._rapidocr_available", return_value=True):
                    with patch(
                        "local_ocr._run_rapidocr",
                        return_value="stable local text",
                    ):
                        with patch("local_ocr._run_unlimited_ocr") as unlimited:
                            self.assertEqual(
                                converter._convert_path("image.png"),
                                "stable local text",
                            )
        unlimited.assert_not_called()

    def test_explicit_rapidocr_gpu(self):
        converter = LocalOcrImageConverter(engine="rapidocr-gpu")
        with patch("local_ocr._run_rapidocr", return_value="GPU text") as runner:
            self.assertEqual(converter._convert_path("image.png"), "GPU text")
        runner.assert_called_once_with("image.png", use_cuda=True)
        self.assertIn("NVIDIA CUDA", converter.last_engine)

    def test_rejects_unknown_engine(self):
        with self.assertRaises(ValueError):
            LocalOcrImageConverter(engine="unknown")

    def test_public_path_conversion_rejects_empty_output(self):
        converter = LocalOcrImageConverter(engine="tesseract")
        with patch.object(converter, "_convert_path", return_value="  "):
            with self.assertRaisesRegex(RuntimeError, "empty output"):
                converter.convert_path("image.png")


if __name__ == "__main__":
    unittest.main()
