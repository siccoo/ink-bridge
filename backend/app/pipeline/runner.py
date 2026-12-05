"""Orchestrates one batch: preprocess -> OCR -> structure -> validate -> (AI repair) -> save."""

import logging
from datetime import datetime, timezone

from sqlmodel import Session, delete, select

from ..config import get_settings
from ..db import engine
from ..models import Batch, Page, Record, SourceTemplate
from ..storage import get_storage
from .llm_repair import suggest_repairs
from .normalize import mark_duplicates, norm_date, normalize_row
from .ocr import get_provider
from .preprocess import load_images, preprocess
from .structuring import looks_like_header_row, structure

log = logging.getLogger(__name__)

# Below this share of recognised columns, a table-based OCR result is considered unusable and the
# page is re-read with the AI extractor (when configured).
TABLE_QUALITY_MIN = 0.5
# Document AI page orientation -> clockwise quarter turns that make the page upright
ORIENTATION_FIX = {"PAGE_RIGHT": 3, "PAGE_DOWN": 2, "PAGE_LEFT": 1}


def template_dict(t: SourceTemplate) -> dict:
    return {"name": t.name, "description": t.description, "columns": t.columns, "header_fields": t.header_fields}


def process_page(session: Session, page: Page, template: dict) -> list[dict]:
    s = get_settings()
    storage = get_storage()
    img = load_images(storage.get(page.storage_path), page.filename)[page.meta.get("pdf_page", 0)]
    prep = lambda rotation: preprocess(img, max_side=s.max_image_side, rotation=rotation,  # noqa: E731
                                       expect_landscape=template.get("landscape", True))
    processed = prep(page.meta.get("rotation_override"))
    jpeg = processed.to_jpeg()

    provider = get_provider()
    result = provider.extract(jpeg, template)
    # OCR saw the page sideways/upside down: turn it and read once more (skipped if the user chose a rotation)
    turns = ORIENTATION_FIX.get(result.meta.get("orientation", ""), 0)
    if turns and page.meta.get("rotation_override") is None:
        processed = prep((processed.meta["rotation"] + turns) % 4)
        jpeg = processed.to_jpeg()
        result = provider.extract(jpeg, template)
    page.processed_path = storage.put(f"{page.batch_id}/processed/{page.id}.jpg", jpeg)
    rows, header, quality = structure(result, template)
    used = provider.name

    if quality < TABLE_QUALITY_MIN and provider.name != "openai" and s.openai_enabled:
        from .ocr.openai_vision import OpenAIVision

        result = OpenAIVision().extract(jpeg, template, ocr_text=result.text or None)
        rows, header, quality = structure(result, template)
        used = f"{provider.name}+openai"

    records = []
    for i, row in enumerate(r for r in rows if not looks_like_header_row(r, template["columns"])):
        cells, row_flags, needs_review = normalize_row(row, template, s.review_confidence_threshold)
        records.append({"row_index": i, "cells": cells, "flags": row_flags, "needs_review": needs_review})

    suggest_repairs(jpeg, template, records)

    page.ocr_provider = used
    page.meta = {**page.meta, **processed.meta, "table_quality": round(quality, 2), "rows": len(records),
                 "header": {k: {"value": v.text, "confidence": v.confidence} for k, v in header.items()},
                 **({"synthetic": True} if result.meta.get("synthetic") else {})}
    return records


def run_batch(batch_id: str, page_ids: list[str] | None = None) -> None:
    """Background task. Re-running replaces the records of the pages processed."""
    with Session(engine) as session:
        batch = session.get(Batch, batch_id)
        if not batch:
            return
        template = template_dict(session.get(SourceTemplate, batch.source_template_id))
        batch.status, batch.error = "processing", None
        session.add(batch)
        session.commit()

        pages = session.exec(select(Page).where(Page.batch_id == batch_id).order_by(Page.position)).all()
        if page_ids:
            pages = [p for p in pages if p.id in page_ids]
        failures = 0
        for page in pages:
            page.status = "processing"
            session.add(page)
            session.commit()
            try:
                records = process_page(session, page, template)
                session.exec(delete(Record).where(Record.page_id == page.id))
                for r in records:
                    session.add(Record(batch_id=batch_id, page_id=page.id, **r))
                page.status, page.error = "done", None
                # first page that reports sheet header values fills the batch header (unless user set it)
                types = {h["key"]: h.get("type") for h in template.get("header_fields", [])}
                for k, v in page.meta.get("header", {}).items():
                    if v["value"] and not batch.header.get(k):
                        value = norm_date(v["value"])[0] if types.get(k) == "date" else v["value"]
                        batch.header = {**batch.header, k: value}
            except Exception as exc:
                log.exception("page %s failed", page.id)
                failures += 1
                page.status, page.error = "failed", str(exc)[:500]
            session.add(page)
            session.commit()

        # cross-page duplicate check
        all_records = session.exec(select(Record).where(Record.batch_id == batch_id)).all()
        dicts = [{"cells": r.cells, "flags": list(r.flags), "needs_review": r.needs_review} for r in all_records]
        mark_duplicates(dicts)
        for rec, d in zip(all_records, dicts):
            if d["flags"] != rec.flags:
                rec.flags, rec.needs_review = d["flags"], d["needs_review"]
                session.add(rec)

        batch.status = "failed" if failures and failures == len(pages) else "review"
        if failures:
            batch.error = f"{failures} of {len(pages)} page(s) failed"
        batch.updated_at = datetime.now(timezone.utc)
        session.add(batch)
        session.commit()
