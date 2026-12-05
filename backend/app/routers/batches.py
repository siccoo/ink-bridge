import json
import mimetypes
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import func
from sqlmodel import Session, delete, select

from ..auth import User, current_user
from ..db import get_session
from ..models import Batch, Destination, Page, Record, SourceTemplate
from ..pipeline.normalize import normalize_value
from ..pipeline.preprocess import load_images
from ..pipeline.runner import run_batch
from ..services import owned, owned_batch
from ..storage import get_storage

router = APIRouter(prefix="/api")

ALLOWED = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".bmp", ".pdf"}
MAX_FILE_MB = 25


def _stats(session: Session, batch_id: str) -> dict:
    rows = session.exec(select(Record.status, Record.needs_review, func.count()).where(Record.batch_id == batch_id)
                        .group_by(Record.status, Record.needs_review)).all()
    s = {"total": 0, "needs_review": 0, "verified": 0, "transferred": 0, "rejected": 0, "pending": 0}
    for status, needs, n in rows:
        s["total"] += n
        s[status] = s.get(status, 0) + n
        if needs and status == "pending":
            s["needs_review"] += n
    return s


@router.get("/batches")
def list_batches(user: User = Depends(current_user), session: Session = Depends(get_session)):
    batches = session.exec(select(Batch).where(Batch.owner_id == user.id).order_by(Batch.created_at.desc())).all()
    pages = dict(session.exec(select(Page.batch_id, func.count()).group_by(Page.batch_id)).all())
    return [{**b.model_dump(), "pages": pages.get(b.id, 0), "stats": _stats(session, b.id)} for b in batches]


@router.post("/batches")
async def create_batch(
    background: BackgroundTasks,
    name: str = Form(...),
    template_id: str = Form(...),
    destination_id: str | None = Form(None),
    header: str = Form("{}"),
    process: bool = Form(True),
    files: list[UploadFile] = File(...),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    owned(session, SourceTemplate, template_id, user.id)
    if destination_id:
        owned(session, Destination, destination_id, user.id)
    batch = Batch(owner_id=user.id, name=name, source_template_id=template_id, destination_id=destination_id or None,
                  header={k: v for k, v in json.loads(header or "{}").items() if v})
    session.add(batch)
    session.flush()
    storage = get_storage()
    position = 0
    for f in files:
        ext = ("." + f.filename.rsplit(".", 1)[-1].lower()) if "." in (f.filename or "") else ""
        if ext not in ALLOWED:
            raise HTTPException(400, f"{f.filename}: unsupported file type (use JPG, PNG, WEBP, TIFF or PDF)")
        data = await f.read()
        if len(data) > MAX_FILE_MB * 1024 * 1024:
            raise HTTPException(400, f"{f.filename}: larger than {MAX_FILE_MB} MB")
        path = storage.put(f"{batch.id}/original/{position:03d}{ext}", data)
        n_pages = len(load_images(data, f.filename)) if ext == ".pdf" else 1
        for i in range(n_pages):
            label = f"{f.filename} (page {i + 1})" if n_pages > 1 else f.filename
            session.add(Page(batch_id=batch.id, filename=label, storage_path=path, position=position,
                             meta={"pdf_page": i} if ext == ".pdf" else {}))
            position += 1
    session.commit()
    if process:
        background.add_task(run_batch, batch.id)
    return {"id": batch.id}


@router.get("/batches/{batch_id}")
def get_batch(batch_id: str, user: User = Depends(current_user), session: Session = Depends(get_session)):
    b = owned_batch(session, batch_id, user.id)
    pages = session.exec(select(Page).where(Page.batch_id == b.id).order_by(Page.position)).all()
    order = {p.id: p.position for p in pages}
    records = sorted(session.exec(select(Record).where(Record.batch_id == b.id)).all(),
                     key=lambda r: (order.get(r.page_id, 0), r.row_index))
    template = session.get(SourceTemplate, b.source_template_id)
    return {"batch": b, "template": template, "pages": pages, "records": records, "stats": _stats(session, b.id)}


class BatchPatch(BaseModel):
    name: str | None = None
    destination_id: str | None = None
    header: dict[str, Any] | None = None


@router.patch("/batches/{batch_id}")
def patch_batch(batch_id: str, body: BatchPatch, user: User = Depends(current_user), session: Session = Depends(get_session)):
    b = owned_batch(session, batch_id, user.id)
    if body.destination_id:
        owned(session, Destination, body.destination_id, user.id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(b, k, v)
    b.updated_at = datetime.now(timezone.utc)
    session.add(b)
    session.commit()
    return b


@router.delete("/batches/{batch_id}")
def delete_batch(batch_id: str, user: User = Depends(current_user), session: Session = Depends(get_session)):
    b = owned_batch(session, batch_id, user.id)
    session.exec(delete(Record).where(Record.batch_id == b.id))
    session.exec(delete(Page).where(Page.batch_id == b.id))
    session.delete(b)
    session.commit()
    return {"ok": True}


class ProcessIn(BaseModel):
    page_ids: list[str] | None = None


@router.post("/batches/{batch_id}/process")
def process(batch_id: str, body: ProcessIn, background: BackgroundTasks, user: User = Depends(current_user),
            session: Session = Depends(get_session)):
    b = owned_batch(session, batch_id, user.id)
    if b.status == "processing":
        raise HTTPException(409, "Batch is already processing")
    b.status = "processing"
    session.add(b)
    session.commit()
    background.add_task(run_batch, b.id, body.page_ids)
    return {"ok": True}


# Pages ----------------------------------------------------------------------------------------

def _owned_page(session: Session, page_id: str, user_id: str) -> Page:
    p = session.get(Page, page_id)
    if not p:
        raise HTTPException(404, "Page not found")
    owned_batch(session, p.batch_id, user_id)
    return p


@router.get("/pages/{page_id}/image")
def page_image(page_id: str, processed: bool = True, user: User = Depends(current_user), session: Session = Depends(get_session)):
    p = _owned_page(session, page_id, user.id)
    path = p.processed_path if processed and p.processed_path else p.storage_path
    if path.endswith(".pdf"):
        if not p.processed_path:
            raise HTTPException(404, "PDF page not rendered yet")
        path = p.processed_path
    return Response(get_storage().get(path), media_type=mimetypes.guess_type(path)[0] or "image/jpeg",
                    headers={"Cache-Control": "private, max-age=60"})


class RotateIn(BaseModel):
    quarter_turns: int  # +1 = 90° clockwise


@router.post("/pages/{page_id}/rotate")
def rotate_page(page_id: str, body: RotateIn, background: BackgroundTasks, user: User = Depends(current_user),
                session: Session = Depends(get_session)):
    """Rotate relative to the current result and re-read the page."""
    p = _owned_page(session, page_id, user.id)
    current = p.meta.get("rotation", 0)
    p.meta = {**p.meta, "rotation_override": (current + body.quarter_turns) % 4}
    session.add(p)
    session.commit()
    background.add_task(run_batch, p.batch_id, [p.id])
    return {"ok": True}


# Records --------------------------------------------------------------------------------------

class RecordPatch(BaseModel):
    values: dict[str, Any] | None = None  # {col_key: new value as typed by the reviewer}
    status: str | None = None  # pending | verified | rejected | transferred (entered by hand)


@router.patch("/records/{record_id}")
def patch_record(record_id: str, body: RecordPatch, user: User = Depends(current_user), session: Session = Depends(get_session)):
    r = session.get(Record, record_id)
    if not r:
        raise HTTPException(404, "Record not found")
    b = owned_batch(session, r.batch_id, user.id)
    template = session.get(SourceTemplate, b.source_template_id)
    cols = {c["key"]: c for c in template.columns}
    if body.values:
        cells = dict(r.cells)
        for k, raw in body.values.items():
            if k not in cols:
                continue
            value, flags, _ = normalize_value(cols[k], "" if raw is None else str(raw))
            if cols[k].get("required") and value in (None, ""):
                flags = [*flags, "missing_required"]
            prev = cells.get(k, {})
            cells[k] = {"value": value, "raw": prev.get("raw", ""), "confidence": 1.0, "flags": flags, "edited": True}
        r.cells = cells
    if body.status:
        if body.status not in ("pending", "verified", "rejected", "transferred"):
            raise HTTPException(400, "Invalid status")
        r.status = body.status
    r.needs_review = any(set(c.get("flags", [])) - {"auto_corrected"} for c in r.cells.values()) or \
        bool(set(r.flags) & {"duplicate_suspected"})
    r.updated_at = datetime.now(timezone.utc)
    session.add(r)
    session.commit()
    session.refresh(r)
    return r


class VerifyIn(BaseModel):
    record_ids: list[str] | None = None
    all_clean: bool = False  # verify every pending row that has no issues


@router.post("/batches/{batch_id}/verify")
def verify(batch_id: str, body: VerifyIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    b = owned_batch(session, batch_id, user.id)
    q = select(Record).where(Record.batch_id == b.id, Record.status == "pending")
    records = session.exec(q).all()
    n = 0
    for r in records:
        if (body.record_ids and r.id in body.record_ids) or (body.all_clean and not r.needs_review):
            r.status = "verified"
            session.add(r)
            n += 1
    session.commit()
    stats_after = _stats(session, b.id)
    if stats_after["pending"] == 0 and stats_after["total"]:
        b.status = "verified"
        session.add(b)
        session.commit()
    return {"verified": n, "stats": stats_after}
