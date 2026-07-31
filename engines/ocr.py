"""Independent adapters for RapidOCR, Tesseract, and Unlimited-OCR."""

from __future__ import annotations

import shutil
from pathlib import Path

import local_ocr
from engines.base import EngineError, OcrAdapter


class RapidOcrAdapter(OcrAdapter):
    key = "rapidocr-cpu"

    def __init__(self, *, use_cuda: bool = False, fallback: bool = False):
        self.use_cuda = use_cuda
        self.fallback = fallback
        self.key = "rapidocr-gpu" if use_cuda else "rapidocr-cpu"
        if use_cuda:
            self.label = "RapidOCR PP-OCRv6 Small (NVIDIA CUDA)"
        elif fallback:
            self.label = "RapidOCR PP-OCRv6 Small (CPU fallback)"
        else:
            self.label = "RapidOCR PP-OCRv6 Small (CPU)"

    @property
    def available(self) -> bool:
        return (
            local_ocr._rapidocr_cuda_available()
            if self.use_cuda
            else local_ocr._rapidocr_available()
        )

    def convert_image(self, image_path: str | Path) -> str:
        try:
            return local_ocr._run_rapidocr(
                str(image_path),
                use_cuda=self.use_cuda,
            )
        except Exception as error:
            raise EngineError(self.key, str(error)) from error


class TesseractAdapter(OcrAdapter):
    key = "tesseract"

    def __init__(self, languages: str, *, fallback: bool = False):
        self.languages = languages
        prefix = "Tesseract fallback" if fallback else "Tesseract"
        self.label = f"{prefix} ({languages})"

    @property
    def available(self) -> bool:
        return shutil.which("tesseract") is not None

    def convert_image(self, image_path: str | Path) -> str:
        try:
            return local_ocr._run_tesseract(str(image_path), self.languages)
        except Exception as error:
            raise EngineError(self.key, str(error)) from error


class UnlimitedOcrAdapter(OcrAdapter):
    key = "unlimited"
    label = "Unlimited-OCR (MLX Int4)"
    experimental = True

    @property
    def available(self) -> bool:
        return local_ocr._mlx_supported()

    def convert_image(self, image_path: str | Path) -> str:
        try:
            return local_ocr._run_unlimited_ocr(str(image_path))
        except Exception as error:
            raise EngineError(self.key, str(error)) from error


class AutoOcrAdapter(OcrAdapter):
    key = "auto"
    label = "Auto"

    def __init__(self, languages: str):
        self.languages = languages
        self.last_label: str | None = None

    @property
    def available(self) -> bool:
        return any(candidate.available for candidate in self._candidates())

    def _candidates(self) -> list[OcrAdapter]:
        candidates: list[OcrAdapter] = []
        cuda = RapidOcrAdapter(use_cuda=True)
        if cuda.available:
            candidates.append(cuda)
        cpu = RapidOcrAdapter(fallback=True)
        if cpu.available:
            candidates.append(cpu)
        tesseract = TesseractAdapter(self.languages, fallback=True)
        if tesseract.available:
            candidates.append(tesseract)
        return candidates

    def convert_image(self, image_path: str | Path) -> str:
        errors: list[str] = []
        for candidate in self._candidates():
            try:
                text = candidate.convert_image(image_path)
                self.last_label = candidate.label
                return text
            except EngineError as error:
                errors.append(f"{candidate.label}: {error}")
        detail = "; ".join(errors) or "No local OCR runtime is installed"
        raise EngineError(
            self.key,
            f"No local OCR engine could process the image. {detail}",
            retryable=False,
        )
