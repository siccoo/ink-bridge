from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class OcrCell:
    text: str
    confidence: float = 1.0


@dataclass
class OcrTable:
    header_rows: list[list[OcrCell]] = field(default_factory=list)
    body_rows: list[list[OcrCell]] = field(default_factory=list)


@dataclass
class OcrResult:
    provider: str
    text: str = ""
    tables: list[OcrTable] = field(default_factory=list)
    # key/value pairs found outside tables, e.g. "Venue: Josite Pharmacy"
    form_fields: dict[str, OcrCell] = field(default_factory=dict)
    # Providers that understand the template (LLM vision) may return rows already keyed by column.
    rows: list[dict[str, OcrCell]] | None = None
    header: dict[str, OcrCell] = field(default_factory=dict)
    meta: dict = field(default_factory=dict)


class OcrProvider(Protocol):
    name: str

    def extract(self, image_jpeg: bytes, template: dict) -> OcrResult: ...
