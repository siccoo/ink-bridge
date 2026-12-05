"""Shared lookups used by several routers and the transfer adapters."""

from fastapi import HTTPException
from sqlmodel import Session, select

from .mapping.engine import apply_rules, suggest_rules
from .models import Batch, Destination, FieldMapping, Page, Record, SourceTemplate
from .pipeline.runner import template_dict


def owned(session: Session, model, obj_id: str, owner_id: str):
    obj = session.get(model, obj_id)
    if obj is None:
        raise HTTPException(404, f"{model.__name__} not found")
    if getattr(obj, "owner_id", owner_id) != owner_id:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


def owned_batch(session: Session, batch_id: str, owner_id: str) -> Batch:
    return owned(session, Batch, batch_id, owner_id)


def get_or_create_mapping(session: Session, template: SourceTemplate, dest: Destination, owner_id: str) -> FieldMapping:
    m = session.exec(select(FieldMapping).where(FieldMapping.source_template_id == template.id,
                                                FieldMapping.destination_id == dest.id)).first()
    if m is None:
        m = FieldMapping(owner_id=owner_id, source_template_id=template.id, destination_id=dest.id,
                         rules=suggest_rules(template_dict(template), dest.fields))
        session.add(m)
        session.commit()
        session.refresh(m)
    return m


def mapped_records(session: Session, batch: Batch, *, only_verified: bool = True) -> tuple[Destination, list[tuple[Record, dict]]]:
    if not batch.destination_id:
        raise HTTPException(400, "Choose a destination for this batch first")
    dest = session.get(Destination, batch.destination_id)
    template = session.get(SourceTemplate, batch.source_template_id)
    mapping = get_or_create_mapping(session, template, dest, batch.owner_id)
    q = select(Record).join(Page, Page.id == Record.page_id).where(Record.batch_id == batch.id)
    records = session.exec(q.order_by(Page.position, Record.row_index)).all()
    if only_verified:
        records = [r for r in records if r.status in ("verified", "transferred")]
    else:
        records = [r for r in records if r.status != "rejected"]
    return dest, [(r, apply_rules(r.cells, batch.header, mapping.rules, dest.fields)) for r in records]
