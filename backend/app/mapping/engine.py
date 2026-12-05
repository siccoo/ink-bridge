"""Field mapping: paper column -> destination field.

1. Suggest: synonym groups + fuzzy label matching propose which source column feeds each
   destination field, and build value maps between code lists ("M" -> "Male"). An LLM is asked
   only about required fields the rules could not resolve.
2. Apply: turn a verified record into the destination's payload, conforming values to the
   destination's options and reporting anything missing.

Rules are stored per (source template, destination) pair and are editable by the user.
"""

import json
import logging
import re
from datetime import datetime
from typing import Any

from ..config import get_settings
from ..textutil import norm, similarity

log = logging.getLogger(__name__)

SYNONYMS: list[set[str]] = [
    {"name", "full name", "client name", "name of client", "patient name", "names", "beneficiary name",
     "student name", "respondent name", "surname and other names"},
    {"phone", "phone number", "phone no", "mobile", "mobile number", "telephone", "tel", "gsm", "contact",
     "contact number", "phone numbers"},
    {"age", "age years", "age in years", "age yrs"},
    {"sex", "gender"},
    {"address", "client address", "home address", "residential address", "location", "residence"},
    {"date", "test date", "actual test date", "visit date", "date of visit", "date of test", "date tested"},
    {"test result", "result", "test outcome", "rdt result", "mrdt result"},
    {"remarks", "remark", "comments", "notes", "comment"},
    {"venue", "facility", "site", "health facility"},
    {"community", "ward", "village", "settlement"},
]
AUTO_ACCEPT = 0.7


def _group(label: str) -> int | None:
    n = norm(label)
    for i, g in enumerate(SYNONYMS):
        if n in g:
            return i
    return None


def _label_score(a_labels: list[str], b_labels: list[str]) -> tuple[float, str]:
    best = (0.0, "fuzzy")
    for a in a_labels:
        ga = _group(a)
        for b in b_labels:
            if ga is not None and ga == _group(b):
                return 0.97, "synonym"
            s = similarity(a, b)
            if s > best[0]:
                best = (s, "fuzzy")
    return best


def source_candidates(template: dict) -> list[dict]:
    """Columns plus sheet-level header fields (prefixed 'header.') as mapping sources."""
    cands = [{"key": c["key"], "labels": [c["label"], c["key"].replace("_", " "), *c.get("aliases", [])],
              "values": c.get("values", {}), "type": c.get("type", "text")} for c in template["columns"]]
    cands += [{"key": f"header.{h['key']}", "labels": [h["label"], h["key"], *h.get("aliases", [])],
               "values": {}, "type": h.get("type", "text")} for h in template.get("header_fields", [])]
    return cands


def build_value_map(source_values: list[str], options: list[str]) -> dict[str, str]:
    vm = {}
    for v in source_values:
        best = max(options, key=lambda o: similarity(v, o), default=None)
        if best and similarity(v, best) >= 0.8:
            vm[v] = best
    return vm


def suggest_rules(template: dict, fields: list[dict], existing: dict | None = None) -> dict[str, Any]:
    existing = existing or {}
    rules: dict[str, Any] = {}
    cands = source_candidates(template)
    used: set[str] = set()
    for f in fields:
        key = f["key"]
        if key in existing and existing[key].get("method") == "manual":
            rules[key] = existing[key]
            continue
        if f.get("generated"):
            rules[key] = {"source": None, "method": "generated", "confidence": 1.0}
            continue
        f_labels = [f["label"], key.replace("_", " "), *f.get("aliases", [])]
        scored = sorted(((*_label_score(c["labels"], f_labels), c) for c in cands if c["key"] not in used),
                        key=lambda t: t[0], reverse=True)
        rule: dict[str, Any] = {"source": None, "method": "unmapped", "confidence": 0.0}
        if scored and scored[0][0] >= AUTO_ACCEPT:
            score, method, c = scored[0]
            used.add(c["key"])
            rule = {"source": c["key"], "method": method, "confidence": round(score, 2)}
            if f.get("options") and c["values"]:
                rule["value_map"] = build_value_map(list(c["values"].values()), f["options"])
        if rule["source"] is None and f.get("default") is not None:
            rule.update(constant=f["default"], method="default", confidence=1.0)
        rules[key] = rule

    unresolved = [f for f in fields if rules[f["key"]]["method"] == "unmapped" and f.get("required")]
    if unresolved and get_settings().openai_enabled:
        _ai_suggest(template, unresolved, rules, used)
    return rules


def _ai_suggest(template: dict, fields: list[dict], rules: dict, used: set[str]) -> None:
    from openai import OpenAI

    s = get_settings()
    cands = [c for c in source_candidates(template) if c["key"] not in used]
    if not cands:
        return
    keys = [f["key"] for f in fields]
    schema = {"type": "object", "properties": {k: {"type": ["string", "null"]} for k in keys},
              "required": keys, "additionalProperties": False}
    prompt = ("Map destination form fields to source register columns. Answer with the source key, or null when "
              "no column holds that information. Do not guess.\nSource columns: "
              + json.dumps([{"key": c["key"], "labels": c["labels"]} for c in cands])
              + "\nDestination fields: " + json.dumps([{"key": f["key"], "label": f["label"]} for f in fields]))
    try:
        resp = OpenAI(api_key=s.openai_api_key).chat.completions.create(
            model=s.openai_model, temperature=0, messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_schema", "json_schema": {"name": "mapping", "strict": True, "schema": schema}},
        )
        answer = json.loads(resp.choices[0].message.content)
    except Exception:
        log.exception("AI mapping suggestion failed")
        return
    valid = {c["key"] for c in cands}
    for k, src in answer.items():
        if src in valid and src not in used:
            used.add(src)
            rules[k] = {"source": src, "method": "ai", "confidence": 0.7}


# Applying ------------------------------------------------------------------------------------

TRANSFORMS = {
    "upper": lambda v: str(v).upper(),
    "lower": lambda v: str(v).lower(),
    "title": lambda v: str(v).title(),
    "digits": lambda v: re.sub(r"\D", "", str(v)),
    "first_word": lambda v: str(v).split()[0] if str(v).split() else v,
    "last_word": lambda v: str(v).split()[-1] if str(v).split() else v,
    "date_dmy": lambda v: datetime.fromisoformat(str(v)).strftime("%d/%m/%Y"),
    "date_mdy": lambda v: datetime.fromisoformat(str(v)).strftime("%m/%d/%Y"),
    "intl_phone_ng": lambda v: "+234" + str(v)[1:] if str(v).startswith("0") else v,
}


def _conform(value: Any, f: dict, warnings: list[str]) -> Any:
    options = f.get("options")
    if f.get("multi"):
        items = value if isinstance(value, list) else [p.strip() for p in str(value).split(",") if p.strip()]
        if options:
            out = []
            for it in items:
                best = max(options, key=lambda o: similarity(it, o))
                if similarity(it, best) >= 0.8:
                    out.append(best)
                else:
                    warnings.append(f"{f['label']}: '{it}' is not an option")
            return out
        return items
    if options:
        best = max(options, key=lambda o: similarity(str(value), o))
        if similarity(str(value), best) >= 0.8:
            return best
        warnings.append(f"{f['label']}: '{value}' is not one of {options}")
    if f.get("type") == "number":
        try:
            return int(value)
        except (TypeError, ValueError):
            warnings.append(f"{f['label']}: '{value}' is not a number")
    return value


def apply_rules(cells: dict, header: dict, rules: dict, fields: list[dict]) -> dict:
    values: dict[str, Any] = {}
    missing, warnings = [], []
    for f in fields:
        rule = rules.get(f["key"], {})
        if f.get("generated") or rule.get("method") == "generated":
            continue
        value = None
        src = rule.get("source")
        if src:
            value = header.get(src.split(".", 1)[1]) if src.startswith("header.") else (cells.get(src) or {}).get("value")
        if value in (None, "") and rule.get("constant") not in (None, ""):
            value = rule["constant"]
        if value not in (None, ""):
            vm = {norm(k): v for k, v in (rule.get("value_map") or {}).items()}
            value = vm.get(norm(str(value)), value)
            t = rule.get("transform")
            if t in TRANSFORMS:
                try:
                    value = TRANSFORMS[t](value)
                except (ValueError, TypeError):
                    warnings.append(f"{f['label']}: transform '{t}' failed on '{value}'")
            value = _conform(value, f, warnings)
        if value in (None, "", []):
            if f.get("required"):
                missing.append(f["label"])
            continue
        values[f["key"]] = value
    return {"values": values, "missing": missing, "warnings": warnings}
