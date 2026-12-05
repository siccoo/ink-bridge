from app.mapping.engine import apply_rules, suggest_rules
from app.pipeline.normalize import mark_duplicates, norm_phone, normalize_row, repair_overflow
from app.pipeline.ocr.base import OcrCell, OcrTable
from app.pipeline.structuring import table_to_rows
from app.seed import MEDIFLOW_MALARIA, TASAD_REGISTER

T = TASAD_REGISTER


def test_phone_rules():
    assert norm_phone("0803 123 4567") == ("08031234567", [], 1.0)
    assert norm_phone("+234 803 123 4567")[0] == "08031234567"
    assert norm_phone("8031234567")[1] == ["auto_corrected"]
    assert norm_phone("080312345")[1] == ["invalid_phone"]
    assert norm_phone("—")[0] is None


def test_overflow_repair():
    raw = {"address": "3 Pipeline St, 44 F", "age": "", "sex": ""}
    notes = repair_overflow(raw, {"address", "age", "sex"})
    assert raw == {"address": "3 Pipeline St", "age": "44", "sex": "F"}
    assert notes == ["age_moved_from_address"]
    raw = {"address": "10 Fasugba St", "age": "43F", "sex": ""}
    repair_overflow(raw, {"address", "age", "sex"})
    assert raw["age"] == "43" and raw["sex"] == "F"


def test_header_matching_and_rows():
    header = [OcrCell(t) for t in ["S/N", "NAME OF CLIENT", "ADDRESS", "AGE", "SEX", "PHONE NUMBERS",
                                     "Test Result (R/NR)", "Was offered", "Was accepted", "Remarks"]]
    body = [[OcrCell(v, 0.95) for v in ["1", "JOHN DOE", "4 Market Rd", "30", "M", "08031234567", "NR", "", "", ""]],
            [OcrCell("") for _ in range(10)]]
    rows, quality = table_to_rows(OcrTable([header], body), T["columns"])
    assert quality == 1.0 and len(rows) == 1
    cells, _, needs = normalize_row(rows[0], T, 0.8)
    assert cells["name"]["value"] == "John Doe"
    assert cells["sex"]["value"] == "Male"
    assert cells["test_result"]["value"] == "Non-Reactive"
    assert cells["age"]["value"] == 30
    assert not needs


def test_review_flags():
    row = {"name": OcrCell("Jane Roe", 0.55), "age": OcrCell("", 0), "sex": OcrCell("F", 0.9),
           "phone": OcrCell("0803123", 0.9)}
    cells, _, needs = normalize_row(row, T, 0.8)
    assert needs
    assert "low_confidence" in cells["name"]["flags"]
    assert "missing_required" in cells["age"]["flags"]
    assert "invalid_phone" in cells["phone"]["flags"]


def test_duplicates():
    recs = [{"cells": {"name": {"value": "Ada Eze"}, "phone": {"value": "08031234567"}}, "flags": [], "needs_review": False}
            for _ in range(2)]
    mark_duplicates(recs)
    assert all("duplicate_suspected" in r["flags"] for r in recs)


def test_mapping_client_name_to_destination():
    rules = suggest_rules(T, MEDIFLOW_MALARIA["fields"])
    assert rules["client_name"]["source"] == "name"
    assert rules["phone"]["source"] == "phone"
    assert rules["client_address"]["source"] == "address"
    assert rules["sex"]["value_map"] == {"Male": "Male", "Female": "Female"}
    assert rules["test_date"]["source"] == "header.date"
    assert rules["client_code"]["method"] == "generated"
    assert rules["visit_type"]["constant"] == "New Visit"

    cells = {"name": {"value": "John Doe"}, "age": {"value": 30}, "sex": {"value": "Male"},
             "phone": {"value": "08031234567"}, "address": {"value": "4 Market Rd"}}
    out = apply_rules(cells, {"date": "2026-11-18"}, rules, MEDIFLOW_MALARIA["fields"])
    assert out["values"]["client_name"] == "John Doe"
    assert out["values"]["visit_type"] == "New Visit"
    assert out["values"]["test_date"] == "2026-11-18"
    assert out["missing"] == []
