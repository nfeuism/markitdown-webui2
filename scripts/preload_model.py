#!/usr/bin/env python3
"""Download the configured OCR model without loading it into memory."""

import os

from huggingface_hub import snapshot_download

MODEL_ID = os.getenv(
    "MARKITDOWN_OCR_MODEL",
    "sahilchachra/unlimited-ocr-4bit-mlx",
)

print(f"Downloading local OCR model: {MODEL_ID}")
snapshot_download(repo_id=MODEL_ID)
print("Local OCR model is cached and ready.")
