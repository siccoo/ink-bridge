"""Optional AI second opinion for flagged rows.

The LLM never overwrites data. It re-reads only the uncertain rows from the page image and its
reading is attached as a `suggestion` that the reviewer can accept with one click.
"""

import base64
import json
import logging

from ..config import get_settings
from .normalize import normalize_value
from .ocr.openai_vision import describe_template

log = logging.getLogger(__name__)


def suggest_repairs(image_jpeg: bytes, template: dict, records: list[dict]) -> None:
    s = get_settings()
    flagged = [r for r in records if r["needs_review"]]
    if not (s.openai_enabled and s.llm_repair and flagged):
        return
    from openai import OpenAI

    cols = {c["key"]: c for c in template["columns"]}
    keys = list(cols)
    schema = {
        "type": "object",
        "properties": {
            "rows": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"row_index": {"type": "integer"}, **{k: {"type": "string"} for k in keys}},
                    "required": ["row_index", *keys],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["rows"],
        "additionalProperties": False,
    }
    listing = [
        {"row_index": r["row_index"], **{k: r["cells"][k]["raw"] for k in keys}, "issues": sorted(
            {f for k in keys for f in r["cells"][k]["flags"]} | set(r["flags"]))}
        for r in flagged
    ]
    prompt = (
        f"{describe_template(template)}\n\nAn OCR engine read these rows (row_index counts data rows from the top, "
        f"starting at 0) and validation flagged problems. Look at the image and re-read ONLY these rows. Return what is "
        f"actually written; empty string if blank or illegible.\n{json.dumps(listing, ensure_ascii=False)}"
    )
    b64 = base64.b64encode(image_jpeg).decode()
    try:
        resp = OpenAI(api_key=s.openai_api_key).chat.completions.create(
            model=s.openai_model,
            temperature=0,
            messages=[
                {"role": "system", "content": "You check OCR of handwritten registers. Never invent data."},
                {"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "high"}},
                ]},
            ],
            response_format={"type": "json_schema", "json_schema": {"name": "repairs", "strict": True, "schema": schema}},
        )
        rows = json.loads(resp.choices[0].message.content)["rows"]
    except Exception:  # an optional step must never fail the page
        log.exception("LLM repair failed")
        return

    by_index = {r["row_index"]: r for r in flagged}
    for fix in rows:
        rec = by_index.get(fix["row_index"])
        if not rec:
            continue
        for k in keys:
            value, flags, _ = normalize_value(cols[k], fix[k])
            cell = rec["cells"][k]
            if value is not None and value != cell["value"] and not flags:
                cell["suggestion"] = value
