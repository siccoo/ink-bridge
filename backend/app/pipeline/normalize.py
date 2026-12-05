"""Deterministic validation and clean-up of extracted cells.

Every value gets: cleaned `value`, original `raw` text, adjusted `confidence` and `flags`. A row
needs human review when any cell is uncertain or breaks a rule. These checks are plain code,
not AI: they are predictable and explainable to the person reviewing.
"""

import re
from datetime import datetime
from typing import Any

from ..textutil import norm, similarity
from .ocr.base import OcrCell

EMPTY_MARKS = {"", "-", "--", "—", "/", "nil", "none", "n a", "na", "x"}


def _cell(value: Any, raw: str, conf: float, flags: list[str] | None = None) -> dict:
    return {"value": value, "raw": raw, "confidence": round(conf, 3), "flags": flags or []}


def clean_text(raw: str) -> str:
    return re.sub(r"\s+", " ", raw).strip(" .,;:")


def norm_name(raw: str) -> tuple[str | None, list[str], float]:
    v = clean_text(raw)
    if norm(v) in EMPTY_MARKS:
        return None, [], 1.0
    v = re.sub(r"[^A-Za-z\-' .]", "", v).strip()
    flags = [] if len(v) >= 3 else ["suspicious_value"]
    return v.title() if v.isupper() or v.islower() else v, flags, 1.0


def norm_int(raw: str, lo: int, hi: int) -> tuple[int | None, list[str], float]:
    v = clean_text(raw)
    if norm(v) in EMPTY_MARKS:
        return None, [], 1.0
    fixed = v.translate(str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "S": "5"}))
    m = re.search(r"\d{1,3}", fixed)
    if not m:
        return None, ["unreadable"], 0.4
    n = int(m.group())
    factor = 1.0 if fixed == v else 0.85
    if not lo <= n <= hi:
        return n, ["out_of_range"], 0.5
    return n, [], factor


def norm_phone(raw: str, country: str = "NG") -> tuple[str | None, list[str], float]:
    v = clean_text(raw)
    if norm(v) in EMPTY_MARKS:
        return None, [], 1.0
    digits = re.sub(r"\D", "", v.translate(str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1"})))
    if country == "NG":
        if digits.startswith("234") and len(digits) == 13:
            digits = "0" + digits[3:]
        if len(digits) == 10 and digits[0] in "789":
            return "0" + digits, ["auto_corrected"], 0.8
        if len(digits) == 11 and digits.startswith("0") and digits[1] in "789":
            return digits, [], 1.0
        return digits or None, ["invalid_phone"], 0.5
    return (digits or None), ([] if 7 <= len(digits) <= 15 else ["invalid_phone"]), 1.0


def norm_enum(raw: str, values: dict[str, str]) -> tuple[str | None, list[str], float]:
    """values maps codes written on paper to canonical values, e.g. {"M": "Male", "NR": "Non-Reactive"}."""
    v = clean_text(raw)
    if norm(v) in EMPTY_MARKS:
        return None, [], 1.0
    key = norm(v).replace(" ", "")
    for code, canonical in values.items():
        if key == norm(code).replace(" ", "") or key == norm(canonical).replace(" ", ""):
            return canonical, [], 1.0
    best = max(values.items(), key=lambda kv: max(similarity(v, kv[0]), similarity(v, kv[1])))
    score = max(similarity(v, best[0]), similarity(v, best[1]))
    if score >= 0.75:
        return best[1], ["fuzzy_matched"], 0.8
    return v, ["unknown_code"], 0.4


DATE_FORMATS = ["%d/%m/%y", "%d/%m/%Y", "%d-%m-%Y", "%d-%m-%y", "%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d", "%d %b %Y", "%d %B %Y"]


def norm_date(raw: str) -> tuple[str | None, list[str], float]:
    v = clean_text(raw)
    if norm(v) in EMPTY_MARKS:
        return None, [], 1.0
    v2 = re.sub(r"\s*([/\-.])\s*", r"\1", v)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(v2, fmt).date().isoformat(), [], 1.0
        except ValueError:
            continue
    return v, ["invalid_date"], 0.4


def normalize_value(col: dict, raw: str) -> tuple[Any, list[str], float]:
    t = col.get("type", "text")
    if t == "name":
        return norm_name(raw)
    if t == "age":
        return norm_int(raw, 0, 120)
    if t == "int":
        return norm_int(raw, col.get("min", 0), col.get("max", 10**6))
    if t == "phone":
        return norm_phone(raw, col.get("country", "NG"))
    if t == "enum":
        return norm_enum(raw, col.get("values", {}))
    if t == "date":
        return norm_date(raw)
    v = clean_text(raw)
    return (None if norm(v) in EMPTY_MARKS else v), [], 1.0


# Row-level repairs ---------------------------------------------------------------------------

_TRAILING_AGE_SEX = re.compile(r"[,\s]+(\d{1,3})\s*([MFmf])?\s*$")
_AGE_SEX = re.compile(r"^\s*(\d{1,3})\s*([MFmf])\s*$")


def repair_overflow(raw: dict[str, str], keys: set[str]) -> list[str]:
    """Handwriting crosses column lines. Fix the common register cases in place:
    '3 Pipeline St, 44 F' in address with age/sex empty, and '44F' written in the age column."""
    notes = []
    if {"address", "age"} <= keys and not raw.get("age") and raw.get("address"):
        m = _TRAILING_AGE_SEX.search(raw["address"])
        if m and not re.search(r"\d+\s*$", raw["address"][: m.start()]):
            raw["address"] = raw["address"][: m.start()]
            raw["age"] = m.group(1)
            if m.group(2) and "sex" in keys and not raw.get("sex"):
                raw["sex"] = m.group(2).upper()
            notes.append("age_moved_from_address")
    if {"age", "sex"} <= keys and raw.get("age") and not raw.get("sex"):
        m = _AGE_SEX.match(raw["age"])
        if m:
            raw["age"], raw["sex"] = m.group(1), m.group(2).upper()
            notes.append("sex_split_from_age")
    return notes


def normalize_row(row: dict[str, OcrCell], template: dict, threshold: float) -> tuple[dict, list[str], bool]:
    """Returns (cells, row_flags, needs_review)."""
    columns = template["columns"]
    keys = {c["key"] for c in columns}
    raw = {k: (row[k].text if k in row else "") for k in keys}
    original = dict(raw)
    repairs = repair_overflow(raw, keys)

    cells: dict[str, dict] = {}
    needs_review = False
    for col in columns:
        k = col["key"]
        ocr_conf = row[k].confidence if k in row and row[k].text else 1.0
        if raw[k] and not original[k]:
            # moved in by a repair: inherit the confidence of the cell it came from
            src = "address" if "age_moved_from_address" in repairs else "age"
            ocr_conf = row[src].confidence if src in row else 0.7
        value, flags, factor = normalize_value(col, raw[k])
        if raw[k] != original[k]:
            flags = [*flags, "repaired"]
            factor = min(factor, 0.9)
        if col.get("required") and value in (None, ""):
            flags = [*flags, "missing_required"]
        conf = ocr_conf * factor
        if value is not None and conf < threshold:
            flags = [*flags, "low_confidence"]
        cells[k] = _cell(value, original[k], conf, flags)
        if flags and set(flags) - {"auto_corrected"}:
            needs_review = True
    return cells, repairs, needs_review


def mark_duplicates(records: list[dict]) -> None:
    """Flag rows that look like the same person entered twice (same name + phone, or same name + age)."""
    seen: dict[tuple, int] = {}
    for i, r in enumerate(records):
        c = r["cells"]
        name = norm(str(c.get("name", {}).get("value") or ""))
        if not name:
            continue
        for k in (("p", str(c.get("phone", {}).get("value") or "")), ("a", str(c.get("age", {}).get("value") or ""))):
            if not k[1]:
                continue
            sig = (name, *k)
            if sig in seen:
                for j in (seen[sig], i):
                    if "duplicate_suspected" not in records[j]["flags"]:
                        records[j]["flags"].append("duplicate_suspected")
                    records[j]["needs_review"] = True
            else:
                seen[sig] = i
