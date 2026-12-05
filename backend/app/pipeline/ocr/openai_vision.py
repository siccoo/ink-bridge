"""OpenAI vision as an OCR/extraction provider.

Used when Document AI is not configured, or as a fallback when Document AI finds no usable table.
The model is told the exact column list and must answer in a strict JSON schema, so its output goes
through the same validation as any other provider. Self-reported confidence is capped because
LLM confidence is not calibrated; validation and human review decide what is trusted.
"""

import base64
import json

from ...config import get_settings
from .base import OcrCell, OcrResult

LLM_CONFIDENCE_CAP = 0.9


def _client():
    from openai import OpenAI

    return OpenAI(api_key=get_settings().openai_api_key)


def rows_schema(template: dict) -> dict:
    cell = {
        "type": "object",
        "properties": {"text": {"type": "string"}, "confidence": {"type": "number"}},
        "required": ["text", "confidence"],
        "additionalProperties": False,
    }
    col_keys = [c["key"] for c in template["columns"]]
    head_keys = [h["key"] for h in template.get("header_fields", [])]
    return {
        "type": "object",
        "properties": {
            "header": {
                "type": "object",
                "properties": {k: cell for k in head_keys},
                "required": head_keys,
                "additionalProperties": False,
            },
            "rows": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {k: cell for k in col_keys},
                    "required": col_keys,
                    "additionalProperties": False,
                },
            },
        },
        "required": ["header", "rows"],
        "additionalProperties": False,
    }


def describe_template(template: dict) -> str:
    lines = [f"Form: {template['name']}. {template.get('description', '')}", "Columns, left to right:"]
    for c in template["columns"]:
        extra = f" (codes: {c['values']})" if c.get("values") else ""
        lines.append(f"- {c['key']}: printed header '{c['label']}', type {c.get('type', 'text')}{extra}")
    if template.get("header_fields"):
        lines.append("Sheet-level fields: " + ", ".join(f"{h['key']} ('{h['label']}')" for h in template["header_fields"]))
    return "\n".join(lines)


SYSTEM = (
    "You transcribe handwritten and printed paper registers into structured rows. "
    "Transcribe exactly what is written; never invent or 'fix' names, numbers or codes. "
    "The photo may be rotated or skewed. Handwriting often spills across column lines: assign each "
    "value to the column it belongs to by meaning (e.g. a trailing '44 F' after an address is age and sex). "
    "Skip blank rows. Use an empty string for blank or illegible cells and set confidence 0-1 for how sure "
    "you are of each cell's reading."
)


def _parse(content: str) -> OcrResult:
    data = json.loads(content)
    cap = lambda c: OcrCell(c["text"].strip(), min(float(c["confidence"]), LLM_CONFIDENCE_CAP))  # noqa: E731
    rows = [{k: cap(v) for k, v in r.items()} for r in data["rows"]]
    rows = [r for r in rows if any(c.text for c in r.values())]
    header = {k: cap(v) for k, v in data["header"].items()}
    return OcrResult(provider="openai", rows=rows, header=header)


class OpenAIVision:
    name = "openai"

    def __init__(self):
        if not get_settings().openai_enabled:
            raise RuntimeError("Set OPENAI_API_KEY to use the OpenAI provider")
        self.client = _client()
        self.model = get_settings().openai_model

    def extract(self, image_jpeg: bytes, template: dict, ocr_text: str | None = None) -> OcrResult:
        b64 = base64.b64encode(image_jpeg).decode()
        user = [{"type": "text", "text": describe_template(template)}]
        if ocr_text:
            user.append({"type": "text", "text": f"Raw OCR text of the page (may be out of order):\n{ocr_text[:12000]}"})
        user.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "high"}})
        resp = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "register", "strict": True, "schema": rows_schema(template)},
            },
        )
        return _parse(resp.choices[0].message.content)
