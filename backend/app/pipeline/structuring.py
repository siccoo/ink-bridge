"""Turn OCR tables into rows keyed by the source template's columns."""

from ..textutil import norm, similarity
from .ocr.base import OcrCell, OcrResult, OcrTable

HEADER_MATCH_MIN = 0.72


def _labels(col: dict) -> list[str]:
    return [col["label"], col["key"].replace("_", " "), *col.get("aliases", [])]


def match_header(header_texts: list[str], columns: list[dict]) -> dict[int, str]:
    """Assign table column index -> template key using the printed header text (greedy best-first)."""
    scores = []
    for i, text in enumerate(header_texts):
        for col in columns:
            s = max(similarity(text, lbl) for lbl in _labels(col))
            if s >= HEADER_MATCH_MIN:
                scores.append((s, i, col["key"]))
    assigned: dict[int, str] = {}
    used: set[str] = set()
    for s, i, key in sorted(scores, reverse=True):
        if i not in assigned and key not in used:
            assigned[i] = key
            used.add(key)
    return assigned


def _merge_header_rows(rows: list[list[OcrCell]]) -> list[str]:
    width = max((len(r) for r in rows), default=0)
    return [" ".join(r[i].text for r in rows if i < len(r) and r[i].text) for i in range(width)]


def table_to_rows(table: OcrTable, columns: list[dict]) -> tuple[list[dict[str, OcrCell]], float]:
    """Returns (rows, quality) where quality is the share of template columns found in the header."""
    header_rows, body = list(table.header_rows), list(table.body_rows)
    mapping = match_header(_merge_header_rows(header_rows), columns) if header_rows else {}
    # Header sometimes lands in the body (no ruled header row): look at the first rows.
    if len(mapping) < len(columns) / 2:
        for k in range(1, min(3, len(body)) + 1):
            cand = match_header(_merge_header_rows(header_rows + body[:k]), columns)
            if len(cand) > len(mapping) and len(cand) >= len(columns) / 2:
                mapping, body = cand, body[k:]
                break
    # Positional fallback when the column count matches but headers were unreadable.
    width = max((len(r) for r in body), default=0)
    if len(mapping) < len(columns) / 2 and width == len(columns):
        mapping = {i: c["key"] for i, c in enumerate(columns)}

    rows: list[dict[str, OcrCell]] = []
    for r in body:
        row = {key: r[i] for i, key in mapping.items() if i < len(r)}
        meaningful = [c for k, c in row.items() if c.text and k not in ("sn", "serial")]
        if meaningful:
            rows.append(row)
    return rows, len(mapping) / max(len(columns), 1)


def structure(result: OcrResult, template: dict) -> tuple[list[dict[str, OcrCell]], dict[str, OcrCell], float]:
    """Pick the best table on the page and return (rows, header_fields, quality)."""
    header = dict(result.header)
    for hf in template.get("header_fields", []):
        if hf["key"] in header:
            continue
        best = max(
            ((max(similarity(k, l) for l in [hf["label"], *hf.get("aliases", [])]), v) for k, v in result.form_fields.items()),
            default=(0, None),
            key=lambda t: t[0],
        )
        if best[1] is not None and best[0] >= 0.8:
            header[hf["key"]] = best[1]

    if result.rows is not None:
        return result.rows, header, 1.0

    best_rows, best_q = [], 0.0
    for table in result.tables:
        rows, q = table_to_rows(table, template["columns"])
        if (q, len(rows)) > (best_q, len(best_rows)):
            best_rows, best_q = rows, q
    return best_rows, header, best_q


def looks_like_header_row(row: dict[str, OcrCell], columns: list[dict]) -> bool:
    hits = sum(1 for c in columns if c["key"] in row and norm(row[c["key"]].text) == norm(c["label"]))
    return hits >= 2
