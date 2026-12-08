"""Owner-scoped session manifests for browser-parsed contact imports."""

import hashlib
import json
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.api.contract import iso_utc, scoped
from src.core.analytics import capture
from src.core.config import settings
from src.core.models import User
from src.core.models.network import (
    NetworkEvidence,
    NetworkIdentity,
    NetworkImportBatch,
    NetworkImportReceipt,
    NetworkImportSession,
    NetworkPerson,
    NetworkSource,
)
from src.jobify.network.service import lock_directory

ContactField = Literal["name", "firstName", "lastName", "company", "title", "email", "linkedin", "x",
                       "instagram", "connectedOn"]
MAX_BATCHES = 512
ROWS_PER_BATCH = 1000
MAX_SESSION_BYTES = 32 * 1024**2
STATS_AFTER_ROWS = 2000      # an import this large refreshes PostgreSQL's planner statistics (see _refresh_statistics)
WRITE_CHUNK = 1000          # rows decided before one batched write; keeps a 30,000-row commit to about 90 statements


class ImportManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    provider: Literal["csv", "linkedin", "google", "outlook", "vcard"]   # the same checks and delete rules for every one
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
    created = False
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
        created = True
    elif row.manifest != data or manifest.generation != generation - 1:
        raise HTTPException(409, "Cancel the current import before starting a different one")
    payload = describe(db, row)
    db.commit()
    if created:
        capture("network_import_started")        # no properties: not the provider, the size or anything about the file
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


def check_batches_complete(db: Session, session: NetworkImportSession) -> list[NetworkImportBatch]:
    batches = (
        db.query(NetworkImportBatch)
        .filter_by(session_id=session.id)
        .order_by(NetworkImportBatch.batch_index)
        .all()
    )
    expected_rows = session.manifest["row_count"]
    received_rows = sum(b.row_count for b in batches)
    if received_rows != expected_rows:
        raise HTTPException(409, "Not all batches have been uploaded")
    expected_indices = list(range(len(batches)))
    actual_indices = [b.batch_index for b in batches]
    if actual_indices != expected_indices:
        raise HTTPException(409, "Batch indexes are incomplete or non-contiguous")
    return batches


def _decode_unreserved(escape: re.Match[str]) -> str:
    character = chr(int(escape[1], 16))
    if character.isascii() and (character.isalnum() or character in "-._~"):
        return character
    return escape[0].lower()


def normalize_linkedin_url(value: str | None) -> str | None:
    cleaned = value.strip() if isinstance(value, str) else ""
    if not cleaned:
        return None
    if not cleaned.lower().startswith(("http://", "https://")):
        cleaned = "https://" + cleaned.lstrip("/")
    try:
        parsed = urlparse(cleaned)
        netloc = parsed.netloc.lower()
        if not (netloc == "linkedin.com" or netloc.endswith(".linkedin.com")):
            return None
        match = re.fullmatch(r"/in/((?:[A-Za-z0-9._~-]|%[0-9A-Fa-f]{2})+)/?", parsed.path)
        if not match:
            return None
        slug = re.sub(r"%([0-9A-Fa-f]{2})", _decode_unreserved, match[1]).lower()
        if slug in {".", ".."}:
            return None
        return f"https://www.linkedin.com/in/{slug}"
    except Exception:
        return None


def parse_observed_at(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    formats = [
        "%d %b %Y",
        "%d %b %y",
        "%b %d, %Y",
        "%Y-%m-%d",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d %H:%M:%S",
        "%m/%d/%Y",
        "%d/%m/%Y",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(cleaned, fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def _extract_name(row: dict) -> str:
    if "name" in row and isinstance(row["name"], str) and row["name"].strip():
        return row["name"].strip()
    first = row.get("firstName", "").strip() if isinstance(row.get("firstName"), str) else ""
    last = row.get("lastName", "").strip() if isinstance(row.get("lastName"), str) else ""
    if first or last:
        return f"{first} {last}".strip()
    return ""


def load_existing_identities(db: Session, user_id: int) -> dict[tuple[str, str], int | None]:
    rows = (
        db.query(NetworkIdentity.kind, NetworkIdentity.value, NetworkEvidence.person_id)
        .join(NetworkEvidence, NetworkIdentity.evidence_id == NetworkEvidence.id)
        .filter(NetworkIdentity.user_id == user_id)
        .all()
    )
    mapping: dict[tuple[str, str], int | None] = {}
    for kind, value, person_id in rows:
        normalized = normalize_linkedin_url(value) if kind == "linkedin_url" else None
        key = (kind, normalized or value)
        mapping[key] = person_id if key not in mapping or mapping[key] == person_id else None
    return mapping


def _contact_fields(row: dict) -> tuple[tuple[str, str | None, str | None, str | None] | None, str | None]:
    name = _extract_name(row)
    company = (row.get("company") or "").strip() or None
    title = (row.get("title") or "").strip() or None
    url = normalize_linkedin_url(row.get("linkedin"))
    if not name:
        return None, "missing_name"
    if any(len(value or "") > 255 for value in (name, company, title)) or len(url or "") > 512:
        return None, "field_too_long"
    return (name, company, title, url), None


def _identity_target(
    profile_url: str | None,
    existing_identities: dict[tuple[str, str], int | None],
    seen_profiles: set[str],
) -> tuple[int | None, Literal["identity_conflict", "duplicate_in_file"] | None]:
    """Resolve a profile once per file. An ambiguous saved profile always stays a conflict."""
    if profile_url is None:
        return None, None
    key = ("linkedin_url", profile_url)
    target = existing_identities.get(key)
    if target is None and key in existing_identities:
        return None, "identity_conflict"
    if profile_url in seen_profiles:
        return None, "duplicate_in_file"
    seen_profiles.add(profile_url)
    return target, None


def compute_preview(db: Session, user: User, session_id: str) -> dict:
    session = require_session(db, user, session_id)
    batches = check_batches_complete(db, session)
    existing_identities = load_existing_identities(db, user.id)

    total_rows = session.manifest["row_count"]
    valid_rows = 0
    invalid_rows = 0
    new_contacts = 0
    existing_matches = 0
    duplicates_in_file = 0
    conflicts = 0
    seen_profiles: set[str] = set()
    matches: list[tuple[str | None, int | None]] = []

    for batch in batches:
        for row in batch.rows:
            fields, _ = _contact_fields(row)
            if fields is None:
                invalid_rows += 1
                continue

            valid_rows += 1
            li_url = fields[3]
            target, reason = _identity_target(li_url, existing_identities, seen_profiles)
            if reason == "identity_conflict":
                conflicts += 1
                matches.append((li_url, None))
            elif reason == "duplicate_in_file":
                duplicates_in_file += 1
            elif target is not None:
                existing_matches += 1
                matches.append((li_url, target))
            else:
                new_contacts += 1

    saved = scoped(db.query(NetworkPerson), NetworkPerson, user).count()
    generation = generation_for(db, user)
    version_input = [session.id, generation, [batch.digest for batch in batches], matches,
                     valid_rows, new_contacts, duplicates_in_file, conflicts]
    version = hashlib.sha256(json.dumps(version_input, separators=(",", ":")).encode()).hexdigest()

    return {
        "id": session.id,
        "totalRows": total_rows,
        "validRows": valid_rows,
        "invalidRows": invalid_rows,
        "newContacts": new_contacts,
        "existingMatches": existing_matches,
        "duplicatesInFile": duplicates_in_file,
        "conflictingRows": conflicts,
        "previewVersion": version,
        "savedContacts": saved,
        "contactLimit": settings.network_max_contacts,
        "overLimit": saved + new_contacts > settings.network_max_contacts,
    }


class CommitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    preview_version: str = Field(alias="previewVersion", pattern=r"^[0-9a-f]{64}$", max_length=64)


def _apply_row(
    user: User,
    source: NetworkSource,
    global_index: int,
    row: dict,
    existing_identities: dict[tuple[str, str], int | None],
    seen_profiles: set[str],
    people: dict[int, NetworkPerson],
) -> tuple[Literal["created", "matched", "skipped", "invalid"], str | None, dict | None]:
    """Decide what one row becomes, without touching the database: (outcome, issue, pending writes).

    Rows depend only on contacts saved before this import (`existing_identities`, loaded once) and on profile links seen
    earlier in the same file (`seen_profiles`), so a whole chunk can be decided first and written in a few statements.
    `people` holds the already-saved contacts this import matches, so their missing employer or title can be filled in.
    """
    fields, reason = _contact_fields(row)
    if fields is None:
        return "invalid", reason, None

    name, company, title, li_url = fields
    person_id, identity_issue = _identity_target(li_url, existing_identities, seen_profiles)
    if identity_issue:
        return "skipped", identity_issue, None

    observed_at = parse_observed_at(row.get("connectedOn"))
    if observed_at is not None:
        observed_at = observed_at.replace(tzinfo=None)

    person = None
    if person_id is not None:
        outcome: Literal["created", "matched"] = "matched"
        person = people.get(person_id)
        if person:
            if not person.company and company:
                person.company = company
            if not person.title and title and (person.company or "").strip().casefold() == (company or "").casefold():
                person.title = title
    else:
        outcome = "created"
        person = NetworkPerson(user_id=user.id, name=name, company=company, title=title)

    evidence = NetworkEvidence(
        user_id=user.id, person_id=person_id, source_id=source.id, source_key=str(global_index),
        kind="connection" if source.provider == "linkedin" else "imported",
        name=name, company=company, title=title, profile_url=li_url, observed_at=observed_at, imported_at=source.created_at,
    )
    return outcome, None, {"person": person if outcome == "created" else None, "evidence": evidence, "profile": li_url}


log = logging.getLogger(__name__)
NETWORK_TABLES = "network_people, network_evidence, network_identities, network_sources"


def _refresh_statistics(db: Session) -> None:
    """Tell PostgreSQL how big the Network tables are now. Without fresh statistics it plans foreign-key checks and
    cascades for empty tables and scans every row once per row: measured on 30,000 contacts in CI, re-importing took
    224 s and deleting an import 482 s, and 8 s each after one ANALYZE (0.2 s). ANALYZE counts this transaction's own new
    rows, so running it mid-commit helps the rest of the same commit. Best effort: skipped elsewhere, never fails an import."""
    if db.get_bind().dialect.name != "postgresql":
        return
    try:
        with db.begin_nested():
            db.execute(text(f"ANALYZE {NETWORK_TABLES}"))
    except Exception as error:                      # e.g. the role doesn't own the tables: PostgreSQL warns and moves on
        log.warning("Network statistics refresh skipped (%s)", type(error).__name__)


def _write_chunk(db: Session, user: User, pending: list[dict]) -> None:
    """Three batched inserts for a chunk of rows (new people, their evidence, their profile links), not three per row."""
    new_people = [item["person"] for item in pending if item["person"] is not None]
    db.add_all(new_people)
    db.flush()
    for item in pending:
        if item["person"] is not None:
            item["evidence"].person_id = item["person"].id
    db.add_all([item["evidence"] for item in pending])
    db.flush()
    db.add_all([NetworkIdentity(user_id=user.id, evidence_id=item["evidence"].id, kind="linkedin_url", value=item["profile"])
                for item in pending if item["profile"]])
    db.flush()


def commit_import(db: Session, user: User, session_id: str, preview_version: str) -> dict:
    lock_directory(db, user)
    receipt = db.query(NetworkImportReceipt).filter_by(session_id=session_id, user_id=user.id).one_or_none()
    if receipt is not None:
        if receipt.preview_version != preview_version:
            raise HTTPException(409, "Preview version has expired or changed")
        return receipt.result

    session = require_session(db, user, session_id)
    batches = check_batches_complete(db, session)

    preview = compute_preview(db, user, session_id)
    if preview["previewVersion"] != preview_version:
        raise HTTPException(409, "Preview version has expired or changed")
    if preview["overLimit"]:
        raise HTTPException(409, f"This import would take you past {settings.network_max_contacts:,} saved contacts. "
                                 "Delete an older import or import a smaller file.")

    source = NetworkSource(
        user_id=user.id,
        provider=session.manifest["provider"],
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db.add(source)
    db.flush()

    existing_identities = load_existing_identities(db, user.id)
    matched_ids = {pid for pid in existing_identities.values() if pid is not None}
    people = ({person.id: person for person in db.query(NetworkPerson).filter(
        NetworkPerson.user_id == user.id, NetworkPerson.id.in_(matched_ids))} if matched_ids else {})
    seen_profiles: set[str] = set()
    counts = {"created": 0, "matched": 0, "skipped": 0, "invalid": 0}
    issues = []
    global_row_index = 0
    pending: list[dict] = []
    refreshed = False

    for batch in batches:
        for row in batch.rows:
            global_row_index += 1
            outcome, reason, writes = _apply_row(user, source, global_row_index, row, existing_identities, seen_profiles, people)
            counts[outcome] += 1
            if reason:
                issues.append({"row": global_row_index, "reason": reason})
            if writes:
                pending.append(writes)
            if len(pending) >= WRITE_CHUNK:
                _write_chunk(db, user, pending)
                pending = []
                if not refreshed and session.manifest["row_count"] >= STATS_AFTER_ROWS:
                    _refresh_statistics(db)          # after the first chunk, so the rest is planned for real sizes
                    refreshed = True
    if pending:
        _write_chunk(db, user, pending)

    db.query(NetworkImportBatch).filter_by(session_id=session.id).delete(synchronize_session=False)
    db.delete(session)
    result = {
        "ok": True,
        "sourceId": source.id,
        "importedAt": iso_utc(source.created_at),
        "created": counts["created"],
        "matched": counts["matched"],
        "skipped": counts["skipped"],
        "invalid": counts["invalid"],
        "total": session.manifest["row_count"],
        "issues": issues,
    }
    db.add(NetworkImportReceipt(session_id=session_id, user_id=user.id, source_id=source.id,
                                preview_version=preview_version, result=result))
    db.commit()
    if session.manifest["row_count"] >= STATS_AFTER_ROWS:
        _refresh_statistics(db)                      # committed sizes, for the searches and deletes that follow
        db.commit()
    capture("network_import_committed")          # no properties: not the provider, the counts or anything about the contacts
    return result
