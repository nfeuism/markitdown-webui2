"""Central OCR registry; UI and services never instantiate backends directly."""

from __future__ import annotations

from engines.base import EngineDescriptor, OcrAdapter
from engines.ocr import (
    AutoOcrAdapter,
    RapidOcrAdapter,
    TesseractAdapter,
    UnlimitedOcrAdapter,
)


def create_ocr_adapter(key: str, languages: str) -> OcrAdapter:
    factories = {
        "auto": lambda: AutoOcrAdapter(languages),
        "rapidocr-gpu": lambda: RapidOcrAdapter(use_cuda=True),
        "rapidocr-cpu": RapidOcrAdapter,
        "tesseract": lambda: TesseractAdapter(languages),
        "unlimited": UnlimitedOcrAdapter,
    }
    try:
        return factories[key]()
    except KeyError as error:
        raise ValueError(f"Unsupported local OCR engine: {key}") from error


def engine_catalog(languages: str) -> list[EngineDescriptor]:
    return [
        create_ocr_adapter(key, languages).health()
        for key in (
            "auto",
            "rapidocr-gpu",
            "rapidocr-cpu",
            "tesseract",
            "unlimited",
        )
    ]
