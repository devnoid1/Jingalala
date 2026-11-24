"""Feature-gated endpoints for private Network reads and deletion."""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.core.analytics import capture
from src.core.config import settings
from src.core.models import User
from src.core.network_titles import FUNCTIONS, LEVELS
from src.jobify.network import (
    alerts,
    colleagues,
    duplicates,
    export,
    import_sessions,
    manual,
    packet,
    progress,
    referrals,
    service,
)

log = logging.getLogger(__name__)


def _require_network(response: Response) -> None:
    if not settings.network_enabled:
        raise HTTPException(status_code=404, detail="Network is unavailable")
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/me/network", tags=["Jobify"], dependencies=[Depends(_require_network)])


@router.get("/imports")
def import_state(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    active = import_sessions.active_session(db, user)
    result = {"generation": import_sessions.generation_for(db, user), "activeSessionId": active.id if active else None}
    db.commit()
    return result


@router.post("/imports")
def create_import(manifest: import_sessions.ImportManifest, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return import_sessions.start(db, user, manifest)


@router.get("/imports/{session_id}")
def inspect_import(session_id: str, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return import_sessions.describe(db, import_sessions.require_session(db, user, session_id))


@router.put("/imports/{session_id}/batches/{index:int}")
def upload_batch(session_id: str, index: int, batch: import_sessions.ImportBatch,
                 user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return import_sessions.stage_batch(db, user, session_id, index, batch)


@router.post("/imports/{session_id}/preview")
def preview_import(session_id: str, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return import_sessions.compute_preview(db, user, session_id)


@router.post("/imports/{session_id}/commit")
def commit_import(session_id: str, payload: import_sessions.CommitRequest,
                  user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return import_sessions.commit_import(db, user, session_id, payload.preview_version)


@router.delete("/imports/{session_id}", status_code=204, response_class=Response)
def cancel_import(session_id: str, user: User = CURRENT_USER, db: Session = DB_SESSION) -> None:
    db.delete(import_sessions.require_session(db, user, session_id))
    db.commit()


@router.get("/contacts")
def contacts(page: int = Query(1, ge=1), page_size: int = Query(20, alias="pageSize", ge=1, le=100),
             sort: Literal["name", "recent", "company"] = "name",
             user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return service.list_people(db, user, page, page_size, sort=sort)


def validate_text(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Text contains an unsupported character")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("Text contains an unsupported character") from None
    return value


class AliasPair(BaseModel):
    first: str = Field(min_length=1, max_length=255)
    second: str = Field(min_length=1, max_length=255)
    validate_names = field_validator("first", "second")(validate_text)


@router.get("/company-aliases")
def company_aliases(page: int = Query(1, ge=1), user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return service.list_aliases(db, user, page)


@router.post("/company-aliases")
def save_company_alias(pair: AliasPair, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    try:
        return service.save_alias(db, user, pair.first, pair.second)
    except SQLAlchemyError as error:
        # Driver errors can expose the submitted employer names as bind parameters.
        log.error("Private company alias save failed (%s)", type(error).__name__)
        raise HTTPException(500, "Could not save private alias", headers={"Cache-Control": "no-store"}) from None


@router.delete("/company-aliases/{alias_id:int}", status_code=204, response_class=Response)
def remove_company_alias(alias_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> None:
    service.remove_alias(db, user, alias_id)


class ContactSearch(BaseModel):
    include_aliases: bool = Field(default=False, alias="includeAliases", strict=True)
    source: Literal["csv", "linkedin", "google", "outlook", "vcard", "manual"] | None = None
    search: str = Field(default="", max_length=120)
    company: str = Field(default="", max_length=255)
    tag: str = Field(default="", max_length=manual.MAX_TAG_CHARS)
    function: Literal[FUNCTIONS] | None = None     # type: ignore[valid-type]
    level: Literal[LEVELS] | None = None           # type: ignore[valid-type]
    sort: Literal["name", "recent", "company"] = "name"
    validate_filters = field_validator("search", "company", "tag")(validate_text)


class NewContact(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    company: str | None = Field(default=None, max_length=255)
    title: str | None = Field(default=None, max_length=255)
    profileUrl: str | None = Field(default=None, max_length=512)
    note: str | None = Field(default=None, max_length=manual.MAX_NOTE_CHARS + 200)
    tags: list[str] = Field(default_factory=list, max_length=manual.MAX_TAGS * 2)
    validate_fields = field_validator("name", "company", "title", "profileUrl", "note")(
        lambda v: validate_text(v) if v is not None else v)


class ContactChanges(BaseModel):
    """Only the fields sent are changed. name/company/title work only on contacts added by hand."""
    name: str | None = Field(default=None, min_length=1, max_length=255)
    company: str | None = Field(default=None, max_length=255)
    title: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=manual.MAX_NOTE_CHARS + 200)
    tags: list[str] | None = Field(default=None, max_length=manual.MAX_TAGS * 2)
    validate_fields = field_validator("name", "company", "title", "note")(lambda v: validate_text(v) if v is not None else v)


@router.post("/contacts/search")
def search_contacts(filters: ContactSearch, page: int = Query(1, ge=1),
                    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
                    user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    try:
        result = service.list_people(db, user, page, page_size, filters.search, filters.company, filters.source,
                                     filters.include_aliases, manual.tag_key(filters.tag), filters.function, filters.level,
                                     sort=filters.sort)
        # Which filters were used, never what was typed: no names, employers, terms or result counts.
        capture("network_search", {"has_text": bool(filters.search), "has_company": bool(filters.company),
                                   "has_source": filters.source is not None, "aliases": filters.include_aliases,
                                   "has_tag": bool(filters.tag), "has_function": filters.function is not None,
                                   "has_level": filters.level is not None})
        return result
    except SQLAlchemyError as error:
        # Driver errors can contain the rendered SQL, including private search terms.
        log.error("Saved contact search failed (%s)", type(error).__name__)
        raise HTTPException(500, "Could not search saved contacts", headers={"Cache-Control": "no-store"}) from None


@router.post("/contacts", status_code=201)
def add_contact(body: NewContact, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """Save a contact the user knows, written by hand. Private, free, and labelled "Added by you"."""
    try:
        person_id = manual.create(db, user, name=body.name, company=body.company, title=body.title,
                                  profile_url=body.profileUrl, note=body.note, tags=body.tags)
    except SQLAlchemyError as error:
        log.error("Manual contact save failed (%s)", type(error).__name__)   # never the submitted text
        raise HTTPException(500, "Could not save the contact", headers={"Cache-Control": "no-store"}) from None
    capture("network_contact_added", {"has_note": bool(body.note), "tags": min(len(body.tags), manual.MAX_TAGS)})
    return service.person_detail(db, user, person_id, 1, 20)


@router.patch("/contacts/{person_id:int}")
def change_contact(person_id: int, body: ContactChanges, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    changes = body.model_dump(exclude_unset=True)
    try:
        manual.update(db, user, person_id, changes)
    except SQLAlchemyError as error:
        log.error("Contact update failed (%s)", type(error).__name__)
        raise HTTPException(500, "Could not save the change", headers={"Cache-Control": "no-store"}) from None
    return service.person_detail(db, user, person_id, 1, 20)


class BulkTag(BaseModel):
    personIds: list[Annotated[int, Field(ge=1, le=2_147_483_647)]] = Field(min_length=1, max_length=manual.MAX_BULK)
    add: str | None = Field(default=None, max_length=manual.MAX_TAG_CHARS)
    remove: str | None = Field(default=None, max_length=manual.MAX_TAG_CHARS)
    validate_tags = field_validator("add", "remove")(lambda v: validate_text(v) if v is not None else v)


@router.post("/contacts/tags")
def bulk_tag_contacts(body: BulkTag, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """Add or remove one tag on many of the owner's contacts at once."""
    return manual.bulk_tag(db, user, body.personIds, body.add, body.remove)


class TagRename(BaseModel):
    key: str = Field(min_length=1, max_length=manual.MAX_TAG_CHARS)
    label: str = Field(min_length=1, max_length=manual.MAX_TAG_CHARS)
    validate_fields = field_validator("key", "label")(validate_text)


@router.post("/tags/rename")
def rename_tag(body: TagRename, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """Rename a tag on every contact; renaming to an existing tag merges them."""
    return manual.rename_tag(db, user, body.key, body.label)


class TagKey(BaseModel):
    key: str = Field(min_length=1, max_length=manual.MAX_TAG_CHARS)
    validate_key = field_validator("key")(validate_text)


@router.post("/tags/delete")
def delete_tag(body: TagKey, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """Remove a tag from every contact. The contacts stay."""
    return {"removed": manual.delete_tag(db, user, body.key)}


@router.get("/tags")
def tags(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return {"items": manual.tag_counts(db, user)}


@router.get("/contacts/{person_id:int}")
def contact(person_id: int, page: int = Query(1, ge=1), page_size: int = Query(20, alias="pageSize", ge=1, le=100),
            user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return service.person_detail(db, user, person_id, page, page_size)


MAX_ID = 2_147_483_647     # the database integer range: a larger id could only ever be a 500


class KnownAtJobs(BaseModel):
    jobIds: list[Annotated[int, Field(ge=1, le=MAX_ID)]] = Field(max_length=service.MAX_JOB_IDS)


class KnownAtCompanies(BaseModel):
    companyIds: list[Annotated[int, Field(ge=1, le=2_147_483_647)]] = Field(max_length=service.MAX_JOB_IDS)


@router.post("/companies/known")
def known_at_companies(body: KnownAtCompanies, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """{"counts": {company id: saved contacts at that Founders company}}. Counts only; read-only."""
    return {"counts": {str(cid): n for cid, n in service.known_at_companies(db, user, body.companyIds).items()}}


@router.post("/jobs/known")
def known_at_jobs(body: KnownAtJobs, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """{"counts": {job id: number of saved contacts at that employer}}. Counts only; read-only."""
    return {"counts": {str(job_id): count for job_id, count in service.known_at_jobs(db, user, body.jobIds).items()}}


class AlertSetting(BaseModel):
    enabled: bool = Field(strict=True)


@router.get("/alerts")
def job_alerts(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """Recent jobs at employers where the user has saved contacts. Empty unless the user turned alerts on. In-app only."""
    return alerts.alerts(db, user)


@router.put("/alerts")
def set_job_alerts(body: AlertSetting, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    alerts.set_enabled(db, user, body.enabled)
    capture("network_alerts_changed", {"enabled": body.enabled})
    return alerts.alerts(db, user)


@router.post("/alerts/seen", status_code=204, response_class=Response)
def job_alerts_seen(user: User = CURRENT_USER, db: Session = DB_SESSION) -> None:
    alerts.mark_seen(db, user)


@router.get("/past-employers")
def past_employer_contacts(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """Saved contacts at companies on the user's résumé. A name match only; read-only."""
    return colleagues.suggestions(db, user)


@router.post("/packet")
def referral_packet(request: packet.PacketRequest, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """Assemble (and re-check) a referral packet for one job. Read-only: stores, sends and charges nothing."""
    return packet.build(db, user, request)


@router.get("/context")
def referral_context(job_id: int | None = Query(None, alias="jobId", ge=1, le=MAX_ID),
                     application_id: int | None = Query(None, alias="applicationId", ge=1, le=MAX_ID),
                     user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """The employer and role for "find people for this job", from a job or one of the caller's own applications."""
    if (job_id is None) == (application_id is None):
        raise HTTPException(status_code=422, detail="Give either jobId or applicationId")
    return service.referral_context(db, user, job_id, application_id)


@router.get("/sources")
def sources(page: int = Query(1, ge=1), page_size: int = Query(20, alias="pageSize", ge=1, le=100),
            user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return service.list_sources(db, user, page, page_size)


@router.delete("/contacts/{person_id:int}", status_code=204, response_class=Response)
def delete_contact(person_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> None:
    service.delete_person(db, user, person_id)


@router.delete("/sources/{source_id:int}", status_code=204, response_class=Response)
def delete_source(source_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> None:
    service.delete_source(db, user, source_id)


@router.delete("", status_code=204, response_class=Response)
def delete_directory(user: User = CURRENT_USER, db: Session = DB_SESSION) -> None:
    service.delete_directory(db, user)


# Referral steps live on the application, so they sit under /api/applications; the same switch and no-store header apply.
referral_router = APIRouter(prefix="/api/applications", tags=["Jobify"], dependencies=[Depends(_require_network)])


@router.get("/duplicates")
def possible_duplicates(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """Groups of contacts with the same name and employer and no conflicting LinkedIn profile. Read-only."""
    return duplicates.suggestions(db, user)


@router.post("/duplicates/merge")
def merge_duplicates(body: duplicates.MergeRequest, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """Merge contacts the owner chose into one. Moves every record, tag, note and referral step; removes nothing else."""
    try:
        keep = duplicates.merge(db, user, body)
    except SQLAlchemyError as error:
        log.error("Contact merge failed (%s)", type(error).__name__)
        raise HTTPException(500, "Could not merge the contacts", headers={"Cache-Control": "no-store"}) from None
    capture("network_contacts_merged", {"merged": len(body.merge)})
    return service.person_detail(db, user, keep, 1, 20)


@router.get("/export/contacts")
def export_contacts(after: int = Query(0, ge=0, le=MAX_ID), user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """One page of the owner's contacts with notes, tags, links and sources, for "Download your data". Read-only."""
    return export.contacts_page(db, user, after)


@router.get("/export/referral-steps")
def export_referral_steps(after: int = Query(0, ge=0, le=MAX_ID), user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """One page of every referral step the owner recorded, history included. Read-only."""
    return export.referral_steps_page(db, user, after)


@router.get("/progress")
def referral_progress(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """The owner's own referral counts, per application. Read-only; no other user's data."""
    return progress.progress(db, user)


@router.get("/follow-ups")
def referral_follow_ups(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    """Applications whose referral request is waiting for a reply. In-app only: nothing is sent."""
    return referrals.follow_ups(db, user)


@referral_router.get("/{application_id:int}/referrals")
def referral_timeline(application_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return referrals.timeline(db, user, application_id)


@referral_router.post("/{application_id:int}/referrals")
def add_referral_step(application_id: int, action: referrals.ReferralAction, response: Response,
                      user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    result, created = referrals.record(db, user, application_id, action)
    response.status_code = 201 if created else 200
    if created:
        capture("network_referral_step", {"kind": action.kind})     # the kind only: no application, contact or date
    return result


@referral_router.post("/{application_id:int}/referrals/dismiss-reminder")
def dismiss_referral_reminder(application_id: int, payload: referrals.ReminderDismissal, response: Response,
                              user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    result, created = referrals.dismiss_reminder(db, user, application_id, payload)
    response.status_code = 201 if created else 200
    if created:
        capture("network_referral_step", {"kind": "dismissed"})
    return result
