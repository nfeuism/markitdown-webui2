"""Stable adapter contracts shared by every OCR backend."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


class EngineError(RuntimeError):
    """Normalized engine failure suitable for jobs, history, and retries."""

    def __init__(self, engine: str, message: str, *, retryable: bool = True):
        super().__init__(message)
        self.engine = engine
        self.retryable = retryable


@dataclass(frozen=True)
class EngineDescriptor:
    key: str
    label: str
    available: bool
    cloud: bool = False
    experimental: bool = False


class OcrAdapter(ABC):
    """One image-OCR implementation with a uniform public surface."""

    key: str
    label: str
    cloud = False
    experimental = False

    @property
    @abstractmethod
    def available(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def convert_image(self, image_path: str | Path) -> str:
        raise NotImplementedError

    def health(self) -> EngineDescriptor:
        return EngineDescriptor(
            key=self.key,
            label=self.label,
            available=self.available,
            cloud=self.cloud,
            experimental=self.experimental,
        )
