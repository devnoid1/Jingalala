"""Owner-scoped session manifests for browser-parsed contact imports."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from src.api.contract import iso_utc
from src.core.models import User
from src.core.models.network import NetworkImportBatch, NetworkImportSession
from src.jobify.network.service import lock_directory

ContactField = Literal["name", "firstName", "lastName", "company", "title", "email", "linkedin", "x",
                       "instagram", "connectedOn"]
MAX_BATCHES = 512
ROWS_PER_BATCH = 1000
MAX_SESSION_BYTES = 32 * 1024**2


class ImportManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    provider: Literal["csv", "linkedin"]
    file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$", max_length=64)
    delimiter: Literal[",", ";", "\t", "|"]
    mapping: dict[ContactField, Annotated[int, Field(ge=0, lt=64)]]
    row_count: int = Field(ge=1, le=30_000)
    generation: int = Field(default=0, ge=0)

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
    row = db.query(NetworkImportSession).filter_by(user_id=user.id).with_for_update().one_or_none()
    if row and row.expires_at <= datetime.now(UTC).replace(tzinfo=None):
        db.delete(row)
        db.flush()
        return None
    return row


def describe(db, row):
    batches = (
        db.query(NetworkImportBatch.batch_index, NetworkImportBatch.row_count, NetworkImportBatch.byte_count)
        .filter_by(session_id=row.id).order_by(NetworkImportBatch.batch_index).all()
    )
    return {"id": row.id, "expiresAt": iso_utc(row.expires_at), "manifest": row.manifest,
            "receivedBatchIndexes": [batch.batch_index for batch in batches],
            "receivedRows": sum(batch.row_count for batch in batches),
            "receivedBytes": sum(batch.byte_count for batch in batches)}


def generation_for(db: Session, user: User) -> int:
    # Read after locking the owner. The auth dependency may have loaded an older User.
    return db.query(User.network_import_generation).filter_by(id=user.id).scalar()


def start(db: Session, user: User, manifest: ImportManifest):
    row = active_session(db, user)
    generation = generation_for(db, user)
    data = manifest.model_dump(exclude={"generation"})
    if row is None:
        if manifest.generation != generation:
            db.commit()  # Persist any expiry cleanup before rejecting a stale create.
            raise HTTPException(409, "This import attempt has ended")
        user.network_import_generation = generation + 1
        row = NetworkImportSession(id=uuid4().hex, user_id=user.id, manifest=data,
                                   expires_at=datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1))
        db.add(row)
    elif row.manifest != data or manifest.generation != generation - 1:
        raise HTTPException(409, "Cancel the current import before starting a different one")
    payload = describe(db, row)
    db.commit()
    return payload


def require_session(db: Session, user: User, session_id: str):
    row = active_session(db, user)
    if row is None or row.id != session_id:
        db.commit()  # Persist expiry cleanup.
        raise HTTPException(404, "Import session not found")
    return row


class ImportBatch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    rows: list[dict[ContactField, Annotated[str, Field(max_length=4096)]]] = Field(min_length=1, max_length=ROWS_PER_BATCH)


def stage_batch(db: Session, user: User, session_id: str, index: int, batch: ImportBatch):
    session = require_session(db, user, session_id)
    if not 0 <= index < min(MAX_BATCHES, session.manifest["row_count"]):
        raise HTTPException(422, "Batch index exceeds the import limits")
    fields = set(session.manifest["mapping"])
    for row in batch.rows:
        if row.keys() != fields:
            raise HTTPException(422, "Each row must contain exactly the mapped fields")
        if any("\x00" in value for value in row.values()):
            raise HTTPException(422, "A mapped value contains an unsupported character")
    try:
        content = json.dumps(batch.rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    except UnicodeEncodeError:
        raise HTTPException(422, "A mapped value contains an unsupported character") from None
    digest = hashlib.sha256(content).hexdigest()
    existing = db.query(NetworkImportBatch.digest).filter_by(session_id=session.id, batch_index=index).scalar()
    progress = describe(db, session)
    if existing is not None:
        if existing != digest:
            raise HTTPException(409, "This batch index already contains different rows")
        return progress
    if progress["receivedRows"] + len(batch.rows) > session.manifest["row_count"]:
        raise HTTPException(409, "Batch would exceed the declared row count")
    indices = [*progress["receivedBatchIndexes"], index]
    gaps = max(indices) + 1 - len(indices)
    remaining = session.manifest["row_count"] - progress["receivedRows"] - len(batch.rows)
    if remaining < gaps or remaining > (MAX_BATCHES - len(indices)) * ROWS_PER_BATCH:
        raise HTTPException(409, "Batch leaves insufficient space to complete the import")
    if len(content) > 1024**2 or progress["receivedBytes"] + len(content) > MAX_SESSION_BYTES:
        raise HTTPException(413, "Mapped data exceeds the import byte limit")
    db.add(NetworkImportBatch(session_id=session.id, batch_index=index, rows=batch.rows,
                              digest=digest, byte_count=len(content), row_count=len(batch.rows)))
    db.flush()
    progress = describe(db, session)
    db.commit()
    return progress
