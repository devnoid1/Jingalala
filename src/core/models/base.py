"""The declarative Base every table is defined on, and a helper for inserting provider data safely.

Every model module imports Base from here; `src.core.models` (the package) imports every module, so one
import of the package registers every table on Base.metadata (what Alembic and account deletion walk)."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


def fit_to_columns(model, values: dict) -> dict:
    """Clip string values to their column's declared length (e.g. String(100)).

    Postgres rejects an over-long value and aborts the whole transaction; SQLite silently
    accepts it, so the bug only shows up in production. Job providers send free text, so
    every insert path for shared catalog rows goes through this.
    """
    out = dict(values)
    for column in model.__table__.columns:
        limit = getattr(column.type, "length", None)
        value = out.get(column.name)
        if limit and isinstance(value, str) and len(value) > limit:
            out[column.name] = value[:limit]
    return out
