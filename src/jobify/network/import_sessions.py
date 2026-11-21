"""Owner-scoped session manifests for browser-parsed contact imports."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from src.api.contract import iso_utc
from src.core.models import User
from src.core.models.network import NetworkImportSession
from src.jobify.network.service import lock_directory

ContactField = Literal["name", "firstName", "lastName", "company", "title", "email", "linkedin", "x",
                       "instagram", "connectedOn"]


class ImportManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    provider: Literal["csv", "linkedin"]
    file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$", max_length=64)
    delimiter: Literal[",", ";", "\t", "|"]
    mapping: dict[ContactField, Annotated[int, Field(ge=0, lt=64)]]
    row_count: int = Field(ge=1, le=30_000)

    @field_validator("mapping")
    @classmethod
    def validate_mapping(cls, mapping):
        if not {"name", "firstName", "lastName"}.intersection(mapping):
            raise ValueError("Map at least one name field")
        if len(set(mapping.values())) != len(mapping):
            raise ValueError("Assign each column to one field")
        return mapping


def active_session(db: Session, user: User):
    lock_directory(db, user)
    row = db.query(NetworkImportSession).filter_by(user_id=user.id).one_or_none()
    if row and row.expires_at <= datetime.now(UTC).replace(tzinfo=None):
        db.delete(row)
        db.flush()
        return None
    return row


def describe(row):
    return {"id": row.id, "expiresAt": iso_utc(row.expires_at), "manifest": row.manifest}


def start(db: Session, user: User, manifest: ImportManifest):
    row = active_session(db, user)
    data = manifest.model_dump()
    if row is None:
        row = NetworkImportSession(id=uuid4().hex, user_id=user.id, manifest=data,
                                   expires_at=datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1))
        db.add(row)
    elif row.manifest != data:
        raise HTTPException(409, "Cancel the current import before starting a different one")
    payload = describe(row)
    db.commit()
    return payload


def require_session(db: Session, user: User, session_id: str):
    row = active_session(db, user)
    if row is None or row.id != session_id:
        db.commit()  # Persist expiry cleanup.
        raise HTTPException(404, "Import session not found")
    return row
