"""Free previews for the current candidate's saved jobs."""

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.api.contract import scoped
from src.core.config import settings
from src.core.models import Job, User, UserJob
from src.core.models.apply import ApplyDraft

from . import drafts, service
from .forms import portals

SHORTLIST_LIMIT = 40


def list_saved(db: Session, user: User) -> dict:
    """Return compact cards for recent saved postings with a reviewed preview flow."""
    saved = (
        db.query(Job.id, Job.title, Job.company, Job.location, Job.url, Job.ats_type)
        .join(UserJob, UserJob.job_id == Job.id)
        .filter(UserJob.user_id == user.id, UserJob.saved_at.isnot(None), UserJob.applied_at.is_(None),
                Job.expired_at.is_(None), Job.ats_type.in_(portals.SUBMITTABLE))
        .order_by(UserJob.saved_at.desc(), UserJob.id.desc())
        .limit(SHORTLIST_LIMIT)
        .all()
    )

    if not saved:
        return _response(db, user, [])
    by_job, by_url = {}, {}
    # Match the single-posting flow, including drafts originally started from pasted links.
    priority = {"submitted": 2, "unverified": 1}
    existing = scoped(db.query(ApplyDraft.id, ApplyDraft.job_id, ApplyDraft.url, ApplyDraft.status), ApplyDraft, user)
    for row in existing.filter(ApplyDraft.status.in_((*drafts.ACTIVE, *priority))).order_by(ApplyDraft.id.desc()):
        for index, key in ((by_job, row.job_id), (by_url, portals.identity(row.url))):
            previous = index.get(key)
            if previous is None or priority.get(row.status, 0) > priority.get(previous.status, 0):
                index[key] = row

    items = []
    for job in saved:
        matches = (by_job.get(job.id), by_url.get(portals.identity(job.url)))
        existing_draft = max((row for row in matches if row), default=None,
                             key=lambda row: (priority.get(row.status, 0), row.id))
        items.append({
            "jobId": job.id, "title": job.title, "company": job.company, "location": job.location,
            "portal": job.ats_type, "draftId": existing_draft.id if existing_draft else None,
            "draftStatus": existing_draft.status if existing_draft else None,
        })
    return _response(db, user, items)


def _response(db: Session, user: User, items: list[dict]) -> dict:
    return {
        "items": items, "maxSelection": drafts.MAX_READING,
        "enabled": settings.apply_browser_enabled, "consentGranted": service.has_consent(db, user, "auto_apply"),
    }


def prepare_saved(db: Session, user: User, job_ids: list[int]) -> dict:
    """Start only employer-form reads. Keep each item's result even when another job fails."""
    items = []
    for job_id in job_ids:
        try:
            draft = drafts.create(db, user, job_id, saved_only=True)
        except HTTPException as exc:
            db.rollback()
            reason = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
            items.append({"jobId": job_id, "error": reason})
        else:
            items.append({"jobId": job_id, "draftId": draft["id"], "draftStatus": draft["status"]})
    return {"items": items}
