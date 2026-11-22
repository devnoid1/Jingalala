"""Feature-gated endpoints for private Network reads and deletion."""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.core.analytics import capture
from src.core.config import settings
from src.core.models import User
from src.jobify.network import import_sessions, packet, referrals, service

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
             user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return service.list_people(db, user, page, page_size)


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
    source: Literal["csv", "linkedin"] | None = None
    search: str = Field(default="", max_length=120)
    company: str = Field(default="", max_length=255)
    validate_filters = field_validator("search", "company")(validate_text)


@router.post("/contacts/search")
def search_contacts(filters: ContactSearch, page: int = Query(1, ge=1),
                    page_size: int = Query(20, alias="pageSize", ge=1, le=100),
                    user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    try:
        result = service.list_people(db, user, page, page_size, filters.search, filters.company, filters.source,
                                     filters.include_aliases)
        # Which filters were used, never what was typed: no names, employers, terms or result counts.
        capture("network_search", {"has_text": bool(filters.search), "has_company": bool(filters.company),
                                   "has_source": filters.source is not None, "aliases": filters.include_aliases})
        return result
    except SQLAlchemyError as error:
        # Driver errors can contain the rendered SQL, including private search terms.
        log.error("Saved contact search failed (%s)", type(error).__name__)
        raise HTTPException(500, "Could not search saved contacts", headers={"Cache-Control": "no-store"}) from None


@router.get("/contacts/{person_id:int}")
def contact(person_id: int, page: int = Query(1, ge=1), page_size: int = Query(20, alias="pageSize", ge=1, le=100),
            user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict:
    return service.person_detail(db, user, person_id, page, page_size)


MAX_ID = 2_147_483_647     # the database integer range: a larger id could only ever be a 500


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
