from ...config import get_settings
from .base import OcrCell, OcrProvider, OcrResult, OcrTable

__all__ = ["OcrCell", "OcrProvider", "OcrResult", "OcrTable", "get_provider"]

_cache: dict[str, OcrProvider] = {}


def get_provider(name: str | None = None) -> OcrProvider:
    name = name or get_settings().ocr_provider
    if name not in _cache:
        if name == "google":
            from .google_docai import GoogleDocumentAI

            _cache[name] = GoogleDocumentAI()
        elif name == "openai":
            from .openai_vision import OpenAIVision

            _cache[name] = OpenAIVision()
        else:
            from .demo import DemoOcr

            _cache[name] = DemoOcr()
    return _cache[name]
