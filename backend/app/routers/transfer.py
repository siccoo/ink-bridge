import re
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import User, current_user
from ..db import engine, get_session
from ..models import Batch, Page, Record, SourceTemplate
from ..services import mapped_records, owned_batch
from ..transfer import browser, export, webhook

router = APIRouter(prefix="/api")


@router.get("/batches/{batch_id}/preview")
def preview(batch_id: str, user: User = Depends(current_user), session: Session = Depends(get_session)):
    """Every non-rejected record as the destination will receive it."""
    b = owned_batch(session, batch_id, user.id)
    dest, rows = mapped_records(session, b, only_verified=False)
    return {"destination": dest, "rows": [{"record_id": r.id, "status": r.status, **m} for r, m in rows]}


@router.get("/batches/{batch_id}/export")
def export_batch(batch_id: str, format: Literal["xlsx", "csv", "json"] = "xlsx", include_unverified: bool = False,
                 user: User = Depends(current_user), session: Session = Depends(get_session)):
    b = owned_batch(session, batch_id, user.id)
    dest, rows = mapped_records(session, b, only_verified=not include_unverified)
    if not rows:
        raise HTTPException(400, "No verified records to export yet")
    mapped = [m for _, m in rows]
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", b.name)[:60] or "batch"
    if format == "json":
        return Response(export.to_json(mapped), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{safe}.json"'})
    frame = export.mapped_frame(dest.fields, mapped)
    if format == "csv":
        return Response(export.to_csv(frame), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{safe}.csv"'})
    template = session.get(SourceTemplate, b.source_template_id)
    data = export.to_xlsx(dest.name, frame, export.extracted_frame(template.columns, [r for r, _ in rows]), b.header)
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{safe}.xlsx"'})


class TransferIn(BaseModel):
    method: Literal["webhook", "browser"]
    record_ids: list[str] | None = None
    dry_run: bool = False


def _run_transfer(batch_id: str, method: str, record_ids: list[str] | None, dry_run: bool) -> None:
    with Session(engine) as session:
        b = session.get(Batch, batch_id)
        dest, rows = mapped_records(session, b)
        rows = [(r, m) for r, m in rows if r.status == "verified" and (not record_ids or r.id in record_ids)]
        rows = [(r, m) for r, m in rows if not m["missing"]]
        if not rows:
            b.error = "Nothing to transfer: no verified records with all required fields"
            session.add(b)
            session.commit()
            return
        payloads = [m["values"] for _, m in rows]
        try:
            if method == "webhook":
                results = webhook.send(dest.config, payloads)
            else:
                results = browser.run(dest.config, dest.fields, payloads, dry_run=dry_run)
        except Exception as exc:
            b.error = f"Transfer failed: {exc}"[:500]
            session.add(b)
            session.commit()
            return
        now = datetime.now(timezone.utc).isoformat()
        for (r, _), res in zip(rows, results):
            r.transfer_result = {**res, "method": method, "at": now}
            if res.get("ok") and not res.get("dry_run"):
                r.status = "transferred"
            session.add(r)
        session.commit()
        remaining = session.exec(select(Record).where(Record.batch_id == b.id, Record.status.in_(["pending", "verified"]))).first()
        failed = [res for res in results if not res.get("ok")]
        b.error = f"{len(failed)} record(s) failed to transfer" if failed else None
        if not remaining and not dry_run:
            b.status = "transferred"
        b.updated_at = datetime.now(timezone.utc)
        session.add(b)
        session.commit()


@router.post("/batches/{batch_id}/transfer")
def transfer(batch_id: str, body: TransferIn, background: BackgroundTasks, user: User = Depends(current_user),
             session: Session = Depends(get_session)):
    b = owned_batch(session, batch_id, user.id)
    if body.method == "browser" and not browser.available():
        raise HTTPException(501, "Browser automation needs Playwright: pip install playwright && playwright install chromium")
    dest, rows = mapped_records(session, b)
    ready = [r for r, m in rows if r.status == "verified" and not m["missing"]]
    if not ready:
        raise HTTPException(400, "No verified records with all required fields are ready to transfer")
    b.error = None
    session.add(b)
    session.commit()
    background.add_task(_run_transfer, b.id, body.method, body.record_ids, body.dry_run)
    return {"queued": len(ready) if not body.dry_run else 1}
