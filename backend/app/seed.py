"""Starter configuration created for every new account: the GF-TASAD community-outreach client
register (the paper form) and the Mediflow "Record MALARIA Test" form (a destination)."""

from sqlmodel import Session, select

from .models import Destination, SourceTemplate

TASAD_REGISTER = {
    "name": "GF-TASAD Model Project Client Register",
    "description": "KPN outreach to conduct test in community. One client per row.",
    "columns": [
        {"key": "sn", "label": "S/N", "type": "int", "aliases": ["serial number", "s n"]},
        {"key": "name", "label": "Name of Client", "type": "name", "required": True, "aliases": ["client name", "name"]},
        {"key": "address", "label": "Address", "type": "text", "aliases": ["client address"]},
        {"key": "age", "label": "Age", "type": "age", "required": True},
        {"key": "sex", "label": "Sex", "type": "enum", "required": True, "values": {"M": "Male", "F": "Female"}},
        {"key": "phone", "label": "Phone Number", "type": "phone", "country": "NG", "aliases": ["phone no", "gsm"]},
        {"key": "test_result", "label": "Test Result", "type": "enum",
         "values": {"R": "Reactive", "NR": "Non-Reactive"}, "aliases": ["result", "test result r nr"]},
        {"key": "offered", "label": "Was Offered", "type": "enum", "values": {"Y": "Yes", "N": "No"}},
        {"key": "accepted", "label": "Was Accepted", "type": "enum", "values": {"Y": "Yes", "N": "No"}},
        {"key": "remarks", "label": "Remarks", "type": "text"},
    ],
    "header_fields": [
        {"key": "activity", "label": "Activity"},
        {"key": "venue", "label": "Venue"},
        {"key": "community", "label": "Community"},
        {"key": "date", "label": "Date", "type": "date"},
    ],
}

YES_NO = ["Yes", "No"]

MEDIFLOW_MALARIA = {
    "name": "Mediflow – Record MALARIA Test",
    "description": "TASAD Mediflow report app, Malaria test form.",
    "kind": "browser",
    "fields": [
        {"key": "client_name", "label": "Client Name", "type": "text", "required": True, "aliases": ["full name"]},
        {"key": "client_code", "label": "Client code", "type": "text", "generated": True},
        {"key": "phone", "label": "Phone number", "type": "phone"},
        {"key": "age", "label": "Age", "type": "number", "required": True},
        {"key": "sex", "label": "Sex", "type": "select", "options": ["Male", "Female"], "required": True},
        {"key": "visit_type", "label": "Visit Type", "type": "select", "options": ["New Visit"], "default": "New Visit"},
        {"key": "client_address", "label": "Client Address", "type": "text"},
        {"key": "referred_from", "label": "Referred from", "type": "select"},
        {"key": "symptoms", "label": "Symptoms Presented", "type": "select", "multi": True,
         "options": ["Fever", "Persistent Cough", "Headache", "Chills", "Body Pains", "General Weakness",
                     "Weight Loss", "Night Sweats", "Others"]},
        {"key": "mrdt_tested", "label": "mRDT Tested?", "type": "select", "options": YES_NO},
        {"key": "act_given", "label": "ACT Given", "type": "select", "options": YES_NO},
        {"key": "danger_referral", "label": "Referral for danger signs?", "type": "select", "options": YES_NO},
        {"key": "referred_for", "label": "Clients referred for", "type": "select", "multi": True,
         "options": ["TB Screening", "Antenatal", "Further Malaria Investigation", "Others"]},
        {"key": "test_date", "label": "Actual Test Date", "type": "date", "aliases": ["test date", "date"]},
    ],
    "config": {
        "url": "https://7dxefk1t9gedtzk5f4po.share.dreamflow.app/",
        "flutter": True,
        "submit_text": "Save & Sync",
        "form_steps": [{"action": "wait_for_text", "text": "Record MALARIA Test"}],
        "after_submit_steps": [{"action": "wait", "ms": 2000}],
        "field_overrides": {"test_date": {"kind": "skip"}, "referred_from": {"kind": "dropdown"}},
        "headless": False,
    },
}


def ensure_seed(session: Session, owner_id: str) -> None:
    if session.exec(select(SourceTemplate).where(SourceTemplate.owner_id == owner_id)).first():
        return
    session.add(SourceTemplate(owner_id=owner_id, **TASAD_REGISTER))
    session.add(Destination(owner_id=owner_id, **MEDIFLOW_MALARIA))
    session.commit()
