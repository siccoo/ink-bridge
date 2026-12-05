from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import User, current_user
from ..config import get_settings
from ..db import get_session
from ..mapping.engine import TRANSFORMS, source_candidates, suggest_rules
from ..models import Destination, FieldMapping, SourceTemplate
from ..pipeline.runner import template_dict
from ..seed import ensure_seed
from ..services import get_or_create_mapping, owned
from ..transfer import browser

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/config")
def config(user: User = Depends(current_user)):
    s = get_settings()
    return {
        "ocr_provider": s.ocr_provider,
        "openai_enabled": s.openai_enabled,
        "auth_enabled": s.auth_enabled,
        "browser_transfer_available": browser.available(),
        "review_threshold": s.review_confidence_threshold,
        "transforms": sorted(TRANSFORMS),
        "user": {"id": user.id, "email": user.email},
    }


# Source templates -----------------------------------------------------------------------------

class TemplateIn(BaseModel):
    name: str
    description: str = ""
    columns: list[dict[str, Any]]
    header_fields: list[dict[str, Any]] = []


@router.get("/templates")
def list_templates(user: User = Depends(current_user), session: Session = Depends(get_session)):
    ensure_seed(session, user.id)
    return session.exec(select(SourceTemplate).where(SourceTemplate.owner_id == user.id)).all()


@router.post("/templates")
def create_template(body: TemplateIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    t = SourceTemplate(owner_id=user.id, **body.model_dump())
    session.add(t)
    session.commit()
    session.refresh(t)
    return t


@router.put("/templates/{tid}")
def update_template(tid: str, body: TemplateIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    t = owned(session, SourceTemplate, tid, user.id)
    for k, v in body.model_dump().items():
        setattr(t, k, v)
    session.add(t)
    session.commit()
    session.refresh(t)
    return t


# Destinations ---------------------------------------------------------------------------------

class DestinationIn(BaseModel):
    name: str
    description: str = ""
    kind: str = "export"
    fields: list[dict[str, Any]]
    config: dict[str, Any] = {}


@router.get("/destinations")
def list_destinations(user: User = Depends(current_user), session: Session = Depends(get_session)):
    ensure_seed(session, user.id)
    return session.exec(select(Destination).where(Destination.owner_id == user.id)).all()


@router.post("/destinations")
def create_destination(body: DestinationIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    d = Destination(owner_id=user.id, **body.model_dump())
    session.add(d)
    session.commit()
    session.refresh(d)
    return d


@router.put("/destinations/{did}")
def update_destination(did: str, body: DestinationIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    d = owned(session, Destination, did, user.id)
    for k, v in body.model_dump().items():
        setattr(d, k, v)
    session.add(d)
    session.commit()
    session.refresh(d)
    return d


# Mappings -------------------------------------------------------------------------------------

def _mapping_view(t: SourceTemplate, d: Destination, m: FieldMapping) -> dict:
    return {"id": m.id, "rules": m.rules, "fields": d.fields,
            "sources": [{"key": c["key"], "label": c["labels"][0], "values": c["values"]} for c in source_candidates(template_dict(t))]}


@router.get("/mappings")
def get_mapping(template_id: str, destination_id: str, user: User = Depends(current_user), session: Session = Depends(get_session)):
    t = owned(session, SourceTemplate, template_id, user.id)
    d = owned(session, Destination, destination_id, user.id)
    return _mapping_view(t, d, get_or_create_mapping(session, t, d, user.id))


class MappingIn(BaseModel):
    template_id: str
    destination_id: str
    rules: dict[str, Any]


@router.put("/mappings")
def save_mapping(body: MappingIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    t = owned(session, SourceTemplate, body.template_id, user.id)
    d = owned(session, Destination, body.destination_id, user.id)
    m = get_or_create_mapping(session, t, d, user.id)
    rules = {}
    for k, r in body.rules.items():
        prev = m.rules.get(k, {})
        changed = any(r.get(x) != prev.get(x) for x in ("source", "transform", "constant", "value_map"))
        rules[k] = {**r, "method": "manual", "confidence": 1.0} if changed else r
    m.rules = rules
    session.add(m)
    session.commit()
    return _mapping_view(t, d, m)


@router.post("/mappings/suggest")
def resuggest(body: MappingIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    """Re-run automatic suggestions, keeping rules the user set by hand."""
    t = owned(session, SourceTemplate, body.template_id, user.id)
    d = owned(session, Destination, body.destination_id, user.id)
    m = get_or_create_mapping(session, t, d, user.id)
    m.rules = suggest_rules(template_dict(t), d.fields, existing=m.rules)
    session.add(m)
    session.commit()
    return _mapping_view(t, d, m)
