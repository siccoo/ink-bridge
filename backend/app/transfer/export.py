"""Excel / CSV / JSON export with Pandas + OpenPyXL."""

import io
import json

import pandas as pd
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

REVIEW_FILL = PatternFill("solid", start_color="FFF4CC")


def mapped_frame(dest_fields: list[dict], rows: list[dict]) -> pd.DataFrame:
    cols = [f for f in dest_fields if not f.get("generated")]
    data = []
    for r in rows:
        v = r["values"]
        data.append({f["label"]: (", ".join(v[f["key"]]) if isinstance(v.get(f["key"]), list) else v.get(f["key"]))
                     for f in cols})
    return pd.DataFrame(data, columns=[f["label"] for f in cols])


def extracted_frame(columns: list[dict], records: list) -> pd.DataFrame:
    data = []
    for r in records:
        row = {c["label"]: r.cells.get(c["key"], {}).get("value") for c in columns}
        row["Min confidence"] = round(min((c.get("confidence", 1) for c in r.cells.values()), default=1), 2)
        row["Flags"] = ", ".join(sorted({f for c in r.cells.values() for f in c.get("flags", [])} | set(r.flags)))
        row["Status"] = r.status
        data.append(row)
    return pd.DataFrame(data)


def _autosize(ws) -> None:
    for i, col in enumerate(ws.columns, 1):
        width = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 50)
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.freeze_panes = "A2"


def to_xlsx(dest_name: str, mapped: pd.DataFrame, extracted: pd.DataFrame, header: dict) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        sheet = dest_name[:31] or "Mapped"
        mapped.to_excel(xw, sheet_name=sheet, index=False)
        extracted.to_excel(xw, sheet_name="Extracted", index=False)
        pd.DataFrame(list(header.items()), columns=["Field", "Value"]).to_excel(xw, sheet_name="Sheet info", index=False)
        for ws in xw.book.worksheets:
            _autosize(ws)
        ws = xw.book["Extracted"]
        status_col = list(extracted.columns).index("Flags") + 1 if "Flags" in extracted.columns else None
        if status_col:
            for row in ws.iter_rows(min_row=2):
                if row[status_col - 1].value:
                    for c in row:
                        c.fill = REVIEW_FILL
    return buf.getvalue()


def to_csv(mapped: pd.DataFrame) -> bytes:
    return mapped.to_csv(index=False).encode("utf-8-sig")


def to_json(rows: list[dict]) -> bytes:
    return json.dumps([r["values"] for r in rows], ensure_ascii=False, indent=2, default=str).encode()
