"""Prepare and record review of candidate-supplied fields before ATS form discovery."""

from datetime import datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.api.contract import iso_utc, scoped
from src.core.ats import ats_type_for_url
from src.core.auth.supabase_auth import is_placeholder_email
from src.core.models import Application, Job, User, UserJob
from src.core.models.apply import ApplyConsent, ApplyReview
from src.jobify.jobs.logos import company_key
from src.jobify.jobs.service import match_score, profile_for
from src.jobify.resume import studio

from . import greenhouse, service
from .schemas import ReviewFields

REVIEW_TTL = timedelta(hours=24)
REVIEW_ATS = frozenset({"greenhouse", "lever"})


def _conflict(code: str, message: str) -> HTTPException:
    return HTTPException(409, {"code": code, "message": message})


def _job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


def _owned_review(db: Session, user: User, job_id: int) -> ApplyReview | None:
    return scoped(db.query(ApplyReview), ApplyReview, user).filter_by(job_id=job_id).one_or_none()


def _consent(db: Session, user: User) -> datetime:
    granted_at = scoped(db.query(ApplyConsent.granted_at), ApplyConsent, user).filter_by(
        kind="auto_apply", version=service.CONSENT_VERSION, revoked_at=None,
    ).scalar()
    if granted_at is None:
        raise _conflict("CONSENT_REQUIRED", "Grant permission in Apply settings before creating or approving a draft.")
    return granted_at


def eligible_board(job: Job) -> bool:
    return job.expired_at is None and ats_type_for_url(job.url) in REVIEW_ATS and bool(company_key(job.company))


def _check_job(db: Session, user: User, job: Job) -> int:
    if job.expired_at is not None:
        raise _conflict("JOB_CLOSED", "This job posting is closed.")
    if not eligible_board(job):
        raise _conflict("JOB_UNSUPPORTED", "Application drafts are available for Greenhouse and Lever listings.")
    prefs = service.get_settings(db, user)
    if company_key(job.company) in prefs.blocklist:
        raise _conflict("EMPLOYER_BLOCKED", "This employer is in your blocklist.")
    score = match_score(job, profile_for(db, user))
    if score < prefs.min_match:
        raise _conflict("MATCH_TOO_LOW", "This job is below your minimum match score.")
    tracked = scoped(db.query(UserJob.id), UserJob, user).filter(
        UserJob.job_id == job.id, UserJob.applied_at.is_not(None),
    ).first()
    submitted = scoped(db.query(Application.id), Application, user).filter(
        Application.job_id == job.id, Application.applied_at.is_not(None),
    ).first()
    if tracked or submitted:
        raise _conflict("ALREADY_APPLIED", "You already marked this job as applied.")
    return score


def _prefill(db: Session, user: User) -> ReviewFields:
    profile, _ = studio.get_profile(db, user)
    basics = profile.basics
    form = service.get_profile(db, user).model_dump()
    form["phone"] = form["phone"] or basics.phone.strip()[:255] or None
    email = basics.email.strip()
    return ReviewFields(
        **form,
        name=basics.name.strip()[:255] or None,
        email=email[:255] if email and not is_placeholder_email(email) else None,
    )


def _matches(row: ApplyReview, job: Job, consent_at: datetime, now: datetime) -> bool:
    return (row.expires_at > now and row.consent_at == consent_at
            and (row.posting_url, row.company, row.title) == (job.url, job.company, job.title))


def _render(row: ApplyReview, score: int) -> dict:
    return {
        "jobId": row.job_id,
        "company": row.company,
        "title": row.title,
        "revision": row.revision,
        "match": score,
        "canPreviewEmployerForm": greenhouse.posting_for(row.posting_url) is not None,
        "fields": ReviewFields.model_validate_json(row.fields),
        "reviewedAt": iso_utc(row.reviewed_at),
        "expiresAt": iso_utc(row.expires_at),
    }


def prepare(db: Session, user: User, job_id: int) -> dict:
    service.lock_user(db, user)
    job = _job(db, job_id)
    consent_at = _consent(db, user)
    score = _check_job(db, user, job)
    now = datetime.utcnow()
    row = _owned_review(db, user, job_id)
    if row is not None and _matches(row, job, consent_at, now):
        return _render(row, score)
    fields = _prefill(db, user).model_dump_json()
    if row is None:
        row = ApplyReview(user_id=user.id, job_id=job.id)
        db.add(row)
    row.posting_url, row.company, row.title = job.url, job.company, job.title
    row.revision = str(uuid4())
    row.fields = fields
    row.consent_at = consent_at
    row.reviewed_at = None
    row.expires_at = now + REVIEW_TTL
    result = _render(row, score)
    db.commit()
    return result


def _current(db: Session, user: User, job_id: int, revision: str) -> tuple[ApplyReview, int]:
    row = _owned_review(db, user, job_id)
    if row is None:
        raise HTTPException(404, "Application draft not found")
    job = _job(db, job_id)
    consent_at = _consent(db, user)
    score = _check_job(db, user, job)
    if row.revision != revision or not _matches(row, job, consent_at, datetime.utcnow()):
        raise _conflict("REVIEW_CHANGED", "This draft has changed or expired. Open the latest draft and review it again.")
    return row, score


def edit(db: Session, user: User, job_id: int, revision: str, fields: ReviewFields) -> dict:
    service.lock_user(db, user)
    row, score = _current(db, user, job_id, revision)
    encoded = fields.model_dump_json()
    if encoded != row.fields:
        row.fields = encoded
        row.revision = str(uuid4())
        row.reviewed_at = None
    result = _render(row, score)
    db.commit()
    return result


def approve(db: Session, user: User, job_id: int, revision: str) -> dict:
    service.lock_user(db, user)
    row, score = _current(db, user, job_id, revision)
    if row.reviewed_at is None:
        row.reviewed_at = datetime.utcnow()
    result = _render(row, score)
    db.commit()
    return result


def discard(db: Session, user: User, job_id: int, revision: str) -> None:
    service.lock_user(db, user)
    row = _owned_review(db, user, job_id)
    if row is None:
        return
    if row.revision != revision:
        raise _conflict("REVIEW_CHANGED", "This draft changed. Open the latest draft before discarding it.")
    db.delete(row)
    db.commit()
