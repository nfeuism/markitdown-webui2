"""Cross-platform local image OCR integration for MarkItDown."""

from __future__ import annotations

import importlib.util
import os
import platform
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any, BinaryIO

from markitdown import DocumentConverter, DocumentConverterResult, StreamInfo

DEFAULT_MODEL = "sahilchachra/unlimited-ocr-4bit-mlx"
DEFAULT_PROMPT = "<image>document parsing."
DEFAULT_TESSERACT_LANGUAGES = "chi_sim+eng"
OCR_ENGINES = {
    "auto",
    "mineru",
    "unlimited",
    "rapidocr-gpu",
    "rapidocr-cpu",
    "tesseract",
}
IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff"}
IMAGE_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/bmp",
    "image/tiff",
}
TESSERACT_LANGUAGE_PRESETS = (
    ("chi_sim+eng", "简体中文 + English"),
    ("chi_tra+eng", "繁體中文 + English"),
    ("chi_sim+chi_tra+eng", "简繁中文 + English"),
    ("jpn+eng", "日本語 + English"),
    ("kor+eng", "한국어 + English"),
    ("fra+eng", "Français + English"),
    ("deu+eng", "Deutsch + English"),
    ("spa+eng", "Español + English"),
    ("rus+eng", "Русский + English"),
    ("ara+eng", "العربية + English"),
)


def _mlx_supported() -> bool:
    return (
        platform.system() == "Darwin"
        and platform.machine() == "arm64"
        and importlib.util.find_spec("mlx_vlm") is not None
    )


def _rapidocr_available() -> bool:
    if importlib.util.find_spec("rapidocr") is None:
        return False
    if importlib.util.find_spec("onnxruntime") is None:
        return False
    # Verify the packages can actually be imported (not just metadata on disk).
    # A broken transitive dependency (e.g. Pillow _imaging C extension from a
    # conflicting venv) causes ``from rapidocr import RapidOCR`` to fail at
    # runtime even though ``find_spec`` returned True.
    try:
        from rapidocr import RapidOCR  # noqa: F401

        return True
    except ImportError:
        return False


def _rapidocr_cuda_available() -> bool:
    if not _rapidocr_available():
        return False
    try:
        import onnxruntime as ort

        if platform.system() == "Windows" and hasattr(ort, "preload_dlls"):
            # The Windows installer places CUDA/cuDNN DLLs in site-packages.
            # Preloading lets ONNX Runtime find them without a system CUDA install.
            ort.preload_dlls(directory="")
        return "CUDAExecutionProvider" in ort.get_available_providers()
    except Exception:
        return False


def _model_cache_path(model_id: str) -> Path:
    hub_home = Path(
        os.getenv(
            "HF_HOME",
            Path.home() / ".cache" / "huggingface",
        )
    ) / "hub"
    return hub_home / f"models--{model_id.replace('/', '--')}"


@lru_cache(maxsize=1)
def get_tesseract_languages() -> tuple[str, ...]:
    """Return language and script models visible to the Tesseract executable."""
    executable = shutil.which("tesseract")
    if executable is None:
        return ()
    try:
        completed = subprocess.run(
            [executable, "--list-langs"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return ()

    lines = (completed.stdout + "\n" + completed.stderr).splitlines()
    languages = {
        line.strip()
        for line in lines
        if line.strip() and not line.startswith("List of available languages")
    }
    return tuple(sorted(languages))


def normalize_tesseract_languages(languages: str | None = None) -> str:
    """Normalize a safe ``lang+lang`` selection for Tesseract."""
    selected = languages or os.getenv(
        "MARKITDOWN_TESSERACT_LANG",
        DEFAULT_TESSERACT_LANGUAGES,
    )
    parts = [part.strip() for part in selected.split("+")]
    if not parts or any(
        not part or re.fullmatch(r"[A-Za-z0-9_/-]+", part) is None
        for part in parts
    ):
        raise ValueError("Invalid Tesseract language selection")
    return "+".join(dict.fromkeys(parts))


def _tesseract_language_options(
    installed: tuple[str, ...],
) -> list[dict[str, str]]:
    available = set(installed)
    options = [
        {"value": value, "label": label}
        for value, label in TESSERACT_LANGUAGE_PRESETS
        if set(value.split("+")).issubset(available)
    ]
    preset_values = {option["value"] for option in options}
    options.extend(
        {"value": language, "label": language}
        for language in installed
        if language not in preset_values
    )
    return options


def get_ocr_capabilities() -> dict[str, Any]:
    from mineru_cloud import get_mineru_capabilities

    model_id = os.getenv("MARKITDOWN_OCR_MODEL", DEFAULT_MODEL)
    unlimited_available = _mlx_supported()
    rapidocr_available = _rapidocr_available()
    rapidocr_cuda_available = _rapidocr_cuda_available()
    tesseract_available = shutil.which("tesseract") is not None
    tesseract_languages = get_tesseract_languages()
    default_tesseract_languages = normalize_tesseract_languages()
    mineru = get_mineru_capabilities()
    return {
        "available": (
            unlimited_available
            or rapidocr_available
            or tesseract_available
            or mineru["configured"]
        ),
        "default_engine": "auto",
        "unlimited_available": unlimited_available,
        "rapidocr_available": rapidocr_available,
        "rapidocr_cuda_available": rapidocr_cuda_available,
        "rapidocr_model": "PP-OCRv6 Small (Chinese + English)",
        "tesseract_available": tesseract_available,
        "tesseract_languages": tesseract_languages,
        "tesseract_language_count": len(tesseract_languages),
        "tesseract_language_options": _tesseract_language_options(
            tesseract_languages
        ),
        "default_tesseract_languages": default_tesseract_languages,
        "model_id": model_id,
        "model_cached": _model_cache_path(model_id).exists(),
        "unlimited_experimental": True,
        "mineru": mineru,
        "local_only": not mineru["configured"],
    }


@lru_cache(maxsize=1)
def _load_unlimited_ocr() -> tuple[Any, Any, Any]:
    if not _mlx_supported():
        raise RuntimeError(
            "Unlimited-OCR requires macOS on Apple Silicon and the mlx-vlm package. "
            "Run ./install.sh on the Mac to install local OCR dependencies."
        )

    from mlx_vlm import generate, load

    model_id = os.getenv("MARKITDOWN_OCR_MODEL", DEFAULT_MODEL)
    model, processor = load(model_id)
    _repair_unlimited_processor(processor)
    return model, processor, generate


def _gpt2_byte_decoder() -> dict[str, int]:
    byte_values = (
        list(range(ord("!"), ord("~") + 1))
        + list(range(ord("¡"), ord("¬") + 1))
        + list(range(ord("®"), ord("ÿ") + 1))
    )
    code_points = byte_values[:]
    offset = 0
    for value in range(256):
        if value not in byte_values:
            byte_values.append(value)
            code_points.append(256 + offset)
            offset += 1
    return {chr(code_point): value for value, code_point in zip(byte_values, code_points)}


def _decode_byte_level_text(text: str) -> str:
    reverse_map = _gpt2_byte_decoder()
    output = bytearray()
    for character in text:
        byte_value = reverse_map.get(character)
        if byte_value is None:
            output.extend(character.encode("utf-8"))
        else:
            output.append(byte_value)

    # mlx-vlm can return GPT-2 byte-level glyphs without the usual Ġ (space)
    # or Ċ (newline) markers. Decode every valid UTF-8 sequence so Chinese
    # such as "æľ¬åľ°" is repaired even when those markers are absent.
    # surrogateescape keeps isolated bytes lossless; map them back to their
    # original glyphs so genuine Latin text such as "café" is not corrupted.
    decoded = output.decode("utf-8", errors="surrogateescape")
    byte_encoder = {value: character for character, value in reverse_map.items()}
    return "".join(
        byte_encoder[ord(character) - 0xDC00]
        if 0xDC80 <= ord(character) <= 0xDCFF
        else character
        for character in decoded
    )


def _repair_unlimited_processor(processor: Any) -> bool:
    """Replace the MLX conversion's mismatched SPM decoder with ByteLevel BPE."""
    tokenizer = getattr(processor, "tokenizer", processor)
    backend = getattr(tokenizer, "backend_tokenizer", None)
    if backend is None or not hasattr(tokenizer, "convert_tokens_to_ids"):
        return False

    # The affected Unlimited-OCR vocabulary stores "本地" as GPT-2 byte
    # glyphs. Only patch when the active decoder returns those glyphs instead
    # of valid Chinese, so other compatible MLX models remain untouched.
    probe_token = "æľ¬åľ°"
    try:
        probe_id = tokenizer.convert_tokens_to_ids(probe_token)
        if probe_id is None:
            return False
        probe_text = tokenizer.decode([probe_id], skip_special_tokens=False)
        if probe_text != probe_token or _decode_byte_level_text(probe_text) != "本地":
            return False

        from mlx_vlm.tokenizer_utils import BPEStreamingDetokenizer
        from tokenizers import decoders

        backend.decoder = decoders.ByteLevel()
        if hasattr(processor, "detokenizer"):
            processor.detokenizer = BPEStreamingDetokenizer(tokenizer)
        return True
    except (AttributeError, ImportError, TypeError, ValueError):
        # Post-processing still repairs byte-level text if a future mlx-vlm
        # release changes these private processor attributes.
        return False


def clean_unlimited_output(text: str) -> str:
    """Repair MLX byte tokens and turn grounding titles into Markdown."""
    text = _decode_byte_level_text(text)
    box_pattern = re.compile(
        r"<\|det\|>(?P<kind>\w+)\s+\[[^\]]+\]<\|/det\|>"
    )

    def replace_box(match: re.Match[str]) -> str:
        return "# " if match.group("kind").lower() == "title" else ""

    text = box_pattern.sub(replace_box, text)
    text = re.sub(r"<\|[^|]+\|>", "", text)
    return text.strip()


def _unlimited_output_issue(text: str) -> str | None:
    """Describe obvious generation collapse instead of returning corrupt Markdown."""
    stripped = text.strip()
    if not stripped:
        return "empty output"

    square_count = stripped.count("□")
    if square_count >= 20 or square_count / len(stripped) >= 0.08:
        return f"placeholder flood ({square_count} square characters)"

    normalized_lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in stripped.splitlines()
        if line.strip()
    ]
    repeated_lines = Counter(line for line in normalized_lines if len(line) >= 3)
    if repeated_lines:
        line, count = repeated_lines.most_common(1)[0]
        if count >= 8:
            return f"repeated line {count} times: {line[:60]}"

    for line in normalized_lines:
        repeated_phrase = re.search(r"(.{4,80})(?:\s*\1){5,}", line)
        if repeated_phrase:
            return f"repeated phrase: {repeated_phrase.group(1)[:60]}"
    return None


def _run_unlimited_ocr(image_path: str) -> str:
    model, processor, generate = _load_unlimited_ocr()
    result = generate(
        model,
        processor,
        prompt=os.getenv("MARKITDOWN_OCR_PROMPT", DEFAULT_PROMPT),
        image=image_path,
        max_tokens=int(os.getenv("MARKITDOWN_OCR_MAX_TOKENS", "4096")),
        verbose=False,
    )
    text = clean_unlimited_output(result.text)
    issue = _unlimited_output_issue(text)
    if issue:
        raise RuntimeError(
            "Unlimited-OCR output degenerated "
            f"({issue}). Use Auto or Tesseract for screenshots and small UI text."
        )
    return text


def _run_tesseract(
    image_path: str,
    languages: str | None = None,
) -> str:
    executable = shutil.which("tesseract")
    if executable is None:
        raise RuntimeError(
            "Tesseract is not installed. On macOS run: brew install tesseract"
        )
    selected_languages = normalize_tesseract_languages(languages)
    installed = set(get_tesseract_languages())
    missing = [
        language
        for language in selected_languages.split("+")
        if installed and language not in installed
    ]
    if missing:
        raise RuntimeError(
            "Tesseract language data is not installed: "
            + ", ".join(missing)
        )
    completed = subprocess.run(
        [
            executable,
            image_path,
            "stdout",
            "-l",
            selected_languages,
            "--oem",
            "1",
            "--psm",
            os.getenv("MARKITDOWN_TESSERACT_PSM", "6"),
        ],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=int(os.getenv("MARKITDOWN_TESSERACT_TIMEOUT", "120")),
    )
    return completed.stdout.strip()


@lru_cache(maxsize=2)
def _load_rapidocr(use_cuda: bool) -> Any:
    if not _rapidocr_available():
        raise RuntimeError(
            "RapidOCR is not installed. Run the installer again to add "
            "the PP-OCRv6 Small runtime."
        )
    if use_cuda and not _rapidocr_cuda_available():
        raise RuntimeError(
            "ONNX Runtime CUDA is unavailable. Update the NVIDIA driver or use "
            "RapidOCR CPU."
        )

    from rapidocr import RapidOCR

    params: dict[str, Any] = {
        "Global.log_level": os.getenv("MARKITDOWN_RAPIDOCR_LOG_LEVEL", "warning"),
    }
    if use_cuda:
        params.update(
            {
                "EngineConfig.onnxruntime.use_cuda": True,
                "EngineConfig.onnxruntime.cuda_ep_cfg.device_id": int(
                    os.getenv("MARKITDOWN_OCR_GPU_DEVICE", "0")
                ),
            }
        )
    return RapidOCR(params=params)


def _run_rapidocr(image_path: str, *, use_cuda: bool) -> str:
    result = _load_rapidocr(use_cuda)(image_path)
    if not result or not getattr(result, "txts", None):
        raise RuntimeError("RapidOCR returned empty output")
    return result.to_markdown().strip()


def _stream_extension(stream_info: StreamInfo) -> str:
    extension = (stream_info.extension or "").lower().lstrip(".")
    if extension in IMAGE_EXTENSIONS:
        return extension
    filename = stream_info.filename or stream_info.local_path or ""
    return Path(filename).suffix.lower().lstrip(".")


class LocalOcrImageConverter(DocumentConverter):
    """MarkItDown converter backed by Unlimited-OCR, RapidOCR, and Tesseract."""

    def __init__(
        self,
        engine: str = "auto",
        tesseract_languages: str | None = None,
    ) -> None:
        if engine not in OCR_ENGINES:
            raise ValueError(f"Unsupported OCR engine: {engine}")
        self.engine = engine
        self.tesseract_languages = normalize_tesseract_languages(
            tesseract_languages
        )
        self.last_engine: str | None = None

    def accepts(
        self,
        file_stream: BinaryIO,
        stream_info: StreamInfo,
        **kwargs: Any,
    ) -> bool:
        return (
            _stream_extension(stream_info) in IMAGE_EXTENSIONS
            or (stream_info.mimetype or "").lower() in IMAGE_MIME_TYPES
        )

    def _convert_path(self, image_path: str) -> str:
        if self.engine == "unlimited":
            self.last_engine = "Unlimited-OCR (MLX Int4)"
            return _run_unlimited_ocr(image_path)
        if self.engine == "tesseract":
            self.last_engine = f"Tesseract ({self.tesseract_languages})"
            return _run_tesseract(image_path, self.tesseract_languages)

        if self.engine == "rapidocr-gpu":
            self.last_engine = "RapidOCR PP-OCRv6 Small (NVIDIA CUDA)"
            return _run_rapidocr(image_path, use_cuda=True)
        if self.engine == "rapidocr-cpu":
            self.last_engine = "RapidOCR PP-OCRv6 Small (CPU)"
            return _run_rapidocr(image_path, use_cuda=False)

        errors: list[str] = []
        candidates = []
        if _rapidocr_cuda_available():
            candidates.append(
                (
                    "RapidOCR PP-OCRv6 Small (NVIDIA CUDA)",
                    lambda: _run_rapidocr(image_path, use_cuda=True),
                )
            )
        if _rapidocr_available():
            candidates.append(
                (
                    "RapidOCR PP-OCRv6 Small (CPU fallback)",
                    lambda: _run_rapidocr(image_path, use_cuda=False),
                )
            )
        if shutil.which("tesseract") is not None:
            candidates.append(
                (
                    f"Tesseract fallback ({self.tesseract_languages})",
                    lambda: _run_tesseract(
                        image_path,
                        self.tesseract_languages,
                    ),
                )
            )
        # Unlimited-OCR is intentionally excluded from Auto. It is retained as
        # an explicit experimental option because long-document generation can
        # collapse into repeated phrases even when the runtime itself works.

        for label, runner in candidates:
            try:
                markdown = runner()
                self.last_engine = label
                return markdown
            except Exception as error:
                errors.append(f"{label}: {error}")

        detail = "; ".join(errors) or "No local OCR runtime is installed"
        raise RuntimeError(f"No local OCR engine could process the image. {detail}")

    def convert_path(self, image_path: str | Path) -> str:
        """OCR a local image path and reject empty engine output."""
        markdown = self._convert_path(str(image_path)).strip()
        if not markdown:
            raise RuntimeError("Local OCR returned empty output")
        return markdown

    def convert(
        self,
        file_stream: BinaryIO,
        stream_info: StreamInfo,
        **kwargs: Any,
    ) -> DocumentConverterResult:
        local_path = stream_info.local_path
        temp_path = ""
        try:
            if local_path and os.path.isfile(local_path):
                image_path = local_path
            else:
                suffix = f".{_stream_extension(stream_info) or 'png'}"
                with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp_file:
                    temp_path = temp_file.name
                    shutil.copyfileobj(file_stream, temp_file)
                image_path = temp_path

            markdown = self.convert_path(image_path)
            return DocumentConverterResult(markdown=markdown)
        finally:
            if temp_path:
                try:
                    os.unlink(temp_path)
                except FileNotFoundError:
                    pass


__all__ = [
    "IMAGE_EXTENSIONS",
    "LocalOcrImageConverter",
    "OCR_ENGINES",
    "clean_unlimited_output",
    "get_ocr_capabilities",
    "get_tesseract_languages",
    "normalize_tesseract_languages",
]
