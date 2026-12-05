"""Database tables.

JSON columns hold the flexible parts (column definitions, destination fields, extracted cells) so
that new paper forms and destination apps can be added as configuration, not code.
"""

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def _id() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SourceTemplate(SQLModel, table=True):
    """Describes a paper form / register: which columns it has and how to validate them."""

    id: str = Field(default_factory=_id, primary_key=True)
    owner_id: str = Field(index=True)
    name: str
    description: str = ""
    # [{key, label, type, aliases[], required, values{code: canonical}}]
    columns: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    # [{key, label}] values written once per sheet (venue, date, community ...)
    header_fields: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=_now)


class Destination(SQLModel, table=True):
    """A target system (e.g. Mediflow) and the form fields it expects."""

    id: str = Field(default_factory=_id, primary_key=True)
    owner_id: str = Field(index=True)
    name: str
    description: str = ""
    kind: str = "export"  # export | webhook | browser
    # [{key, label, type, required, options[], multi, aliases[], generated}]
    fields: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    # webhook: {url, headers, batch}; browser: {url, steps, submit_text, flutter}
    config: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=_now)


class FieldMapping(SQLModel, table=True):
    """How a source template's columns feed a destination's fields."""

    id: str = Field(default_factory=_id, primary_key=True)
    owner_id: str = Field(index=True)
    source_template_id: str = Field(index=True, foreign_key="sourcetemplate.id")
    destination_id: str = Field(index=True, foreign_key="destination.id")
    # {dest_key: {source, transform, value_map, constant, confidence, method}}
    rules: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=_now)


class Batch(SQLModel, table=True):
    id: str = Field(default_factory=_id, primary_key=True)
    owner_id: str = Field(index=True)
    name: str
    source_template_id: str = Field(foreign_key="sourcetemplate.id")
    destination_id: str | None = Field(default=None, foreign_key="destination.id")
    # uploaded | processing | review | verified | transferred | failed
    status: str = "uploaded"
    header: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    error: str | None = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class Page(SQLModel, table=True):
    """One image (a PDF is split into one Page per sheet)."""

    id: str = Field(default_factory=_id, primary_key=True)
    batch_id: str = Field(index=True, foreign_key="batch.id")
    filename: str
    storage_path: str
    processed_path: str | None = None
    status: str = "pending"  # pending | processing | done | failed
    ocr_provider: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    error: str | None = None
    position: int = 0


class Record(SQLModel, table=True):
    """One extracted row. `cells` keeps value, raw OCR text, confidence and flags per column."""

    id: str = Field(default_factory=_id, primary_key=True)
    batch_id: str = Field(index=True, foreign_key="batch.id")
    page_id: str = Field(index=True, foreign_key="page.id")
    row_index: int = 0
    # {col_key: {value, raw, confidence, flags[], edited}}
    cells: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    flags: list[str] = Field(default_factory=list, sa_column=Column(JSON))  # row-level flags
    needs_review: bool = False
    status: str = "pending"  # pending | verified | rejected | transferred
    transfer_result: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=_now)
