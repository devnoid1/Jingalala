"""Application drafts for one-click requests and legacy previews.

New requests from Apply use the student's saved profile and exact answers. After a read, a complete form
is queued immediately. Missing required fields enter ``awaiting_answers``; saving the last answer queues the
same application. Workday uses its managed login and can pause at each required question. The nullable
``requested_at`` distinguishes a per-job request from a free preview or a pre-existing draft.

Legacy preview lifecycle (``ApplyDraft.status``)::

    reading -> review -> approved -> submitting -> sending -> submitted
       |         ^          |                        |-> unverified   (clicked, no confirmation page: credits restored)
       v         |          v                        |-> failed       (nothing was sent: credits restored)
     failed      +-- edits / expiry                  '-> reading      (the form changed: read again, credits restored)

Legacy preview rules

- Reading is a dry run (``forms.dry_run``): the browser never submits. It costs nothing.
- Any edit raises ``revision`` and clears the approval, so an approval always covers exactly the
  values on screen. Approval needs every required field answered and expires after
  ``APPLY_APPROVAL_HOURS``.
- Sending needs a second explicit call with ``confirm: true`` and the approved revision. It charges
  ``CREDIT_COSTS["auto_apply"]`` once; any result other than ``submitted`` restores them.
- The relay may republish a queued message until a worker claims it. An abandoned
  ``submitting`` reservation becomes ``failed``. An abandoned ``sending`` attempt
  becomes ``unverified`` and is never re-sent.
- Approved edits to free-text questions go to the answer bank as approved answers, so the next form
  that asks the same question is filled from them.

Workday (``start_workday``, owner's decision 2026-12-04) has no field review: the candidate confirms the
job once, which charges the credits and queues the send at once (``submitting``). The worker creates or
signs in to the portal account, fills every page and submits. When a page asks something the candidate's
data doesn't answer, the run stops before saving that page and releases the reservation.
Requested applications resume once the student answers. Legacy drafts return to review.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import func, update
from sqlalchemy.orm import Session, object_session

from src.api.contract import iso_utc, scoped
from src.core.application_questions import normalize_question
from src.core.config import settings
from src.core.models import Application, Job, User, UserJob
from src.core.models.apply import ApplyAnswer, ApplyDraft
from src.services.credit_service import CREDIT_COSTS, add_credits, deduct_credits

from . import accounts, application_code, candidate, handoff, links, notify, policy, proof, service
from .forms import portals
from .forms.mapping import match_option
from .schemas import BatchDraftInput

ACTIVE = ("awaiting_answers", "reading", "review", "approved", "submitting", "sending")
SENDING = ("submitting", "sending")      # queued / the worker has the browser open
CHOICE_KINDS = ("select", "radio", "combobox", "checkbox", "listbox")
MAX_READING = 3                                   # drafts being read at once, per user
STUCK_AFTER = handoff.STUCK_AFTER
RESUME_MARK = "resume"                           # stored instead of the worker's temp path; replaced at send time
MAX_VALUE = 4000


def _err(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message})


def _fields(d: ApplyDraft) -> list[dict]:
    try:
        return json.loads(d.fields or "[]")
    except ValueError:
        return []


def _owned(db: Session, user: User, draft_id: int, *, lock: bool = False) -> ApplyDraft:
    q = scoped(db.query(ApplyDraft), ApplyDraft, user).filter(ApplyDraft.id == draft_id)
    d = (q.with_for_update() if lock else q).one_or_none()
    if d is None:
        raise _err(404, "NOT_FOUND", "Draft not found")
    return d


def missing_required(fields: list[dict]) -> list[str]:
    return [f["label"] for f in fields if f.get("required") and f.get("value") in (None, "")]


def to_ui(d: ApplyDraft, job: Job | None = None) -> dict:
    fields = _fields(d)
    receipt = json.loads(d.receipt) if d.receipt else None
    return {
        "id": d.id, "jobId": d.job_id, "url": d.url, "portal": d.portal, "status": d.status,
        "company": (job.company if job else None) or d.company, "title": (job.title if job else None) or d.title,
        "revision": d.revision, "approvedRevision": d.approved_revision,
        "approvedAt": iso_utc(d.approved_at), "expiresAt": iso_utc(d.expires_at),
        "noticePending": bool(d.notice_pending), "submittedAt": iso_utc(d.submitted_at), "receipt": receipt, "error": d.error,
        "creditsCharged": d.credits_charged, "cost": CREDIT_COSTS["auto_apply"], "hasProof": proof.has_proof(d),
        "createdAt": iso_utc(d.created_at), "updatedAt": iso_utc(d.updated_at),
        "resumeSha256": d.resume_sha256, "attemptedAt": iso_utc(d.attempted_at),
        "requestedAt": iso_utc(d.requested_at), "missing": missing_required(fields), "resume": _resume_ui(d),
        "fields": [
            {
                "index": i, "label": f.get("label", ""), "kind": f.get("kind", "text"), "required": bool(f.get("required")),
                "status": f.get("status", "ask"), "source": f.get("source", ""), "value": f.get("value"),
                "reason": f.get("reason", ""), "guessed": bool(f.get("guessed")), "matched": f.get("matched", ""),
                "options": f.get("options") or [], "edited": bool(f.get("edited")),
                "editable": f.get("kind") not in ("file", "unknown"),
            }
            for i, f in enumerate(fields)
        ],
    }


def _resume_ui(d: ApplyDraft) -> dict:
    """Which resume will be sent: the one made for this job when there is one, unless the candidate chose the original."""
    db = object_session(d)
    available = bool(db is not None and candidate.tailored_units(db, d.user_id, d.job_id))
    choice = "profile" if d.resume_choice == "profile" else "tailored"
    return {"choice": choice, "tailoredAvailable": available, "using": d.resume_kind or ("tailored" if available and choice == "tailored" else "profile")}


def _job(db: Session, d: ApplyDraft) -> Job | None:
    return db.get(Job, d.job_id) if d.job_id else None


def _expire_stuck(db: Session, d: ApplyDraft) -> None:
    """Recover lost tasks and treat a send that may have left as unverified."""
    if not (d.status in ("reading", *SENDING) and d.updated_at and datetime.utcnow() - d.updated_at > STUCK_AFTER):
        return
    service.lock_user(db, db.get(User, d.user_id))
    db.refresh(d, with_for_update=True)                 # the worker may be writing its result right now
    if d.updated_at and datetime.utcnow() - d.updated_at <= STUCK_AFTER:
        db.commit()
        return
    if d.status == "reading":
        d.status, d.error = "failed", "The form reader did not report back. Nothing was sent."
        d.notice_pending = bool(d.requested_at)
        db.commit()
    elif d.status == "submitting":                     # never picked up: the browser was never opened
        finish(db, d, "failed", "The send never started. Nothing was sent and your credits are back.")
    elif d.status == "sending":
        finish(db, d, "unverified", "The send did not report back. Check your email from the employer before trying again.")
    else:
        db.commit()


# ── read ─────────────────────────────────────────────────────────────────────────────────────────────────

def get(db: Session, user: User, draft_id: int) -> dict:
    d = _owned(db, user, draft_id)
    _expire_stuck(db, d)
    return {**to_ui(d, _job(db, d)), "applicationChallenge": application_code.pending([d]).get(d.id)}


def deliver_application_code(db, user, draft_id, payload):
    application_code.deliver(_owned(db, user, draft_id), payload)


def deliver_notice(db: Session, user: User, draft_id: int) -> bool:
    draft = _owned(db, user, draft_id, lock=True)
    return notify.claim_notice(db, draft, user) and notify.result(db, draft, user)


def posting_statuses(db: Session, user: User, job_ids: list[int]) -> list[dict]:
    latest = scoped(db.query(func.max(ApplyDraft.id)), ApplyDraft, user).filter(
        ApplyDraft.job_id.in_(job_ids)
    ).group_by(ApplyDraft.job_id).scalar_subquery()
    columns = (ApplyDraft.id, ApplyDraft.job_id, ApplyDraft.status, ApplyDraft.updated_at, ApplyDraft.notice_pending,
               ApplyDraft.user_id, ApplyDraft.attempted_at, ApplyDraft.portal)
    rows = scoped(db.query(*columns), ApplyDraft, user)
    cutoff = datetime.utcnow() - STUCK_AFTER
    items = []
    visible = rows.filter(ApplyDraft.id.in_(latest)).all()
    waiting = application_code.pending(visible)
    for row in visible:
        current = row
        if row.status in ("reading", *SENDING) and row.updated_at and row.updated_at < cutoff:
            current = _owned(db, user, row.id)
            _expire_stuck(db, current)
        items.append({**({"needsCode": True} if current.status == "sending" and current.id in waiting else {}),
                      "id": current.id, "jobId": current.job_id, "status": current.status,
                      "updatedAt": iso_utc(current.updated_at), **({"noticePending": True} if current.notice_pending else {})})
    return items


def list_for(db: Session, user: User, job_id: int | None = None) -> list[dict]:
    q = scoped(db.query(ApplyDraft), ApplyDraft, user)
    if job_id is not None:
        q = q.filter(ApplyDraft.job_id == job_id)
    rows = q.order_by(ApplyDraft.id.desc()).limit(50).all()
    for d in rows:
        _expire_stuck(db, d)
    waiting = application_code.pending(rows)
    return [{**to_ui(d, _job(db, d)), "needsCode": d.id in waiting} for d in rows]


# ── create ───────────────────────────────────────────────────────────────────────────────────────────────

def _target(db: Session, job_id: int | None, url: str | None) -> tuple[Job | None, str, str | None, str | None]:
    """(catalog job, posting URL, company, title) for a catalog job id or a pasted link (never both)."""
    if (job_id is None) == (url is None):
        raise _err(422, "BAD_REQUEST", "Send either a job from the list or a job link.")
    if job_id is not None:
        job = db.get(Job, job_id)
        if job is None:
            raise _err(404, "NOT_FOUND", "Job not found")
        if job.expired_at:
            raise _err(409, "JOB_CHANGED", "This posting expired. Check the employer listing.")
        safe_url = portals.clean_link(job.url or "")
        if not safe_url:
            raise _err(422, "UNSUPPORTED_PORTAL", "This posting needs a supported secure employer link.")
        return job, safe_url, job.company, job.title
    clean = portals.clean_link(url or "")
    if clean is None:
        raise links.bad_link()
    job = links.catalog_job(db, clean)
    if job is not None:
        if job.expired_at:
            raise _err(409, "JOB_CHANGED", "This posting expired. Check the employer listing.")
        return job, clean, job.company, job.title
    return None, clean, portals.employer_hint(clean) or None, None


def snapshot_resume(db, user, d):
    data, d.resume_kind = candidate.resume_for(db, user, d.job_id, d.resume_choice)
    with tempfile.TemporaryDirectory(prefix="jg-resume-") as folder:
        path = candidate.resume_pdf(data, folder)
        d.resume_bytes = Path(path).read_bytes() if path else None
    d.resume_sha256 = hashlib.sha256(d.resume_bytes).hexdigest() if d.resume_bytes else None


def attachment(db, user, draft_id):
    data = _owned(db, user, draft_id).resume_bytes
    if not data:
        raise _err(404, "NOT_FOUND", "No saved attachment for this application.")
    return data


def _existing(db, user, job, url):
    rows = scoped(db.query(ApplyDraft), ApplyDraft, user).filter(
        ApplyDraft.status.in_((*ACTIVE, "submitted", "unverified"))
    ).order_by(ApplyDraft.id.desc())
    existing = None
    for row in rows:
        if not (job and row.job_id == job.id) and portals.identity(row.url) != portals.identity(url):
            continue
        if row.status == "submitted":
            raise _err(409, "ALREADY_APPLIED", "Jingalala already sent this application.")
        if row.status == "unverified":
            return row
        existing = existing or row
    return existing


def create(db: Session, user: User, job_id: int | None = None, url: str | None = None, *, apply: bool = False) -> dict:
    if not settings.apply_browser_enabled:
        raise _err(503, "APPLY_UNAVAILABLE", "Applying from Jingalala isn't switched on yet.")
    job, url, company, title = _target(db, job_id, url)
    portal = portals.application_portal(url, apply)
    if apply and portal in portals.ONE_TAP:
        return start_workday(db, user, job_id, True, None if job_id else url, requested=True)
    if portal not in (*portals.SUBMITTABLE, "employer"):
        raise _err(422, "UNSUPPORTED_PORTAL", "This employer's form isn't supported yet. Apply on their site.")
    service.lock_user(db, user)
    if not service.has_consent(db, user, "auto_apply"):
        raise _err(409, "CONSENT_REQUIRED", "Allow Jingalala to submit applications you approve, in Apply settings.")
    existing = _existing(db, user, job, url)
    if existing is not None and (not apply or existing.requested_at or existing.status not in ("review", "approved")):
        db.commit()
        return to_ui(existing, job)
    if scoped(db.query(ApplyDraft), ApplyDraft, user).filter(ApplyDraft.status == "reading").count() >= MAX_READING:
        raise _err(429, "TOO_MANY", "Wait for the forms being read to finish first.")
    if existing is None:
        d = ApplyDraft(user_id=user.id, job_id=job.id if job else None, url=url, portal=portal, status="reading",
                       company=(company or "")[:255] or None, title=(title or "")[:255] or None)
        db.add(d)
    else:
        d = existing
        _clear_approval(d)
        d.status, d.fields, d.signature, d.error = "reading", "[]", None, None
        d.revision += 1
    d.reader_claims = 0
    d.requested_at = datetime.utcnow() if apply else None
    db.commit()
    if not handoff.publish(d, "reading") and not apply:
        waiting = db.query(ApplyDraft).filter_by(id=d.id, status="reading")
        if existing is None:
            removed = waiting.delete()
        else:
            removed = waiting.update({"status": "failed", "error": "Could not queue the form reader."})
        db.commit()
        if not removed:
            return get(db, user, d.id)
        raise _err(503, "BUSY", "Couldn't start reading the form. Try again in a minute.")
    return to_ui(d, job)


def start_workday(db: Session, user: User, job_id: int | None, confirm: bool, url: str | None = None, *, requested: bool = False) -> dict:
    """The candidate's one approval for a Workday job: charge, then queue the whole application."""
    if confirm is not True:
        raise _err(422, "CONFIRM_REQUIRED", "Confirm that you want this application sent.")
    if not settings.apply_browser_enabled:
        raise _err(503, "APPLY_UNAVAILABLE", "Applying from Jingalala isn't switched on yet.")
    job, url, company, title = _target(db, job_id, url)
    portal = portals.detect(url)
    if portal not in portals.ONE_TAP or not url.lower().startswith("https://"):
        raise _err(422, "UNSUPPORTED_PORTAL", "This employer's form isn't supported yet. Apply on their site.")
    for kind in ("auto_apply", "portal_accounts"):
        if not service.has_consent(db, user, kind):
            raise _err(409, "CONSENT_REQUIRED",
                       "Allow Jingalala to submit applications you approve and to create employer logins, in Apply settings.")
    accounts.get_or_create(db, user, portal, url)              # 503 when there is no inbox or vault; commits
    service.lock_user(db, user)
    existing = _existing(db, user, job, url)
    if existing is not None:
        if requested and not existing.requested_at and existing.status in ("review", "approved"):
            existing.requested_at = datetime.utcnow()
            if missing_required(_fields(existing)):
                existing.status = "awaiting_answers"
                db.commit()
                notify.result(db, existing, user)
            else:
                queue_requested(db, user, existing)
            return to_ui(existing, job)
        db.commit()
        return to_ui(existing, job)
    now, cost = datetime.utcnow(), CREDIT_COSTS["auto_apply"]
    d = ApplyDraft(user_id=user.id, job_id=job.id if job else None, url=url, portal=portal, status="submitting", fields="[]",
                   company=(company or "")[:255] or None, title=(title or "")[:255] or None,
                   revision=1, approved_revision=1, approved_at=now, requested_at=now if requested else None,
                   expires_at=now + timedelta(hours=settings.apply_approval_hours), credits_charged=cost)
    policy.check(db, user, d, now)
    snapshot_resume(db, user, d)
    db.add(d)
    db.flush()
    try:   # one commit: the draft and the charge land together, under the user lock
        deduct_credits(db, user.id, cost, action="auto_apply", reference_id=f"apply_draft:{d.id}")   # 402 when short
    except HTTPException:
        db.rollback()
        raise
    if not handoff.publish(d, "submitting") and not requested and _recover_dispatch(db, d, "failed"):
        raise _err(503, "BUSY", "Couldn't start sending. Nothing was sent and your credits are back.")
    return to_ui(d, job)


# ── review ───────────────────────────────────────────────────────────────────────────────────────────────

def _checked_value(f: dict, value) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str):
        raise _err(422, "INVALID_VALUE", f"'{f['label']}' needs text.")
    value = value.strip()
    if len(value) > MAX_VALUE or "\x00" in value:
        raise _err(422, "INVALID_VALUE", f"'{f['label']}' is too long.")
    options = f.get("options") or []
    if f.get("kind") in CHOICE_KINDS and options:
        pick = value if value in options else match_option(value, options)
        if pick is None:
            raise _err(422, "INVALID_VALUE", f"'{value}' is not one of the options for '{f['label']}'.")
        value = pick
    return value


def _clear_approval(d: ApplyDraft) -> None:
    d.approved_revision = d.approved_at = d.expires_at = None
    if d.status == "approved":
        d.status = "review"


def update_fields(db: Session, user: User, draft_id: int, revision: int, values: list[dict]) -> dict:
    """Apply the candidate's edits ({index, value}); any edit voids the approval."""
    service.lock_user(db, user)
    d = _owned(db, user, draft_id, lock=True)
    answering = d.status == "awaiting_answers" and d.requested_at is not None
    if not answering and d.status not in ("review", "approved"):
        raise _err(409, "NOT_EDITABLE", "This draft can't be edited now.")
    if revision != d.revision:
        raise _err(409, "STALE", "The draft changed. Reload it and try again.")
    fields = _fields(d)
    for item in values:
        i = item.get("index")
        if not isinstance(i, int) or not 0 <= i < len(fields):
            raise _err(422, "INVALID_FIELD", "Unknown field.")
        f = fields[i]
        if answering and (not f.get("required") or f.get("value") not in (None, "")):
            raise _err(422, "INVALID_FIELD", "Only unanswered required questions can be updated here.")
        if answering and f.get("kind") == "file" and f.get("source") == "profile:resume" and item.get("value") == RESUME_MARK:
            snapshot_resume(db, user, d)
            if not d.resume_bytes:
                raise _err(422, "RESUME_MISSING", "Add a résumé to your profile first.")
            f.update(value=RESUME_MARK, status="filled")
            continue
        if f.get("kind") in ("file", "unknown"):
            raise _err(422, "INVALID_FIELD", f"'{f['label']}' can't be edited here.")
        f["value"] = _checked_value(f, item.get("value"))
        f["status"] = "filled" if f["value"] is not None else ("ask" if f.get("required") else "skipped")
        f["edited"], f["guessed"] = True, False
        f["source"] = "candidate"
    d.fields = json.dumps(fields)
    d.revision += 1
    _clear_approval(d)
    if answering:
        d.notice_pending = False
        _save_answers(db, user, [fields[item["index"]] for item in values])
        if not missing_required(fields):
            queue_requested(db, user, d)
            if d.status == "failed":
                notify.result(db, d, user)
            return to_ui(d, _job(db, d))
    db.commit()
    return to_ui(d, _job(db, d))


def set_resume(db: Session, user: User, draft_id: int, revision: int, choice: str) -> dict:
    """Send the resume made for this job, or the original. Like any edit, it voids the approval."""
    service.lock_user(db, user)
    d = _owned(db, user, draft_id, lock=True)
    if d.status not in ("review", "approved"):
        raise _err(409, "NOT_EDITABLE", "This draft can't be edited now.")
    if revision != d.revision:
        raise _err(409, "STALE", "The draft changed. Reload it and try again.")
    new = "profile" if choice == "profile" else None
    if new != d.resume_choice:
        d.resume_choice = new
        snapshot_resume(db, user, d)
        d.revision += 1
        _clear_approval(d)
    db.commit()
    return to_ui(d, _job(db, d))


def _save_answers(db: Session, user: User, fields: list[dict]) -> None:
    """Edited or confirmed answers to free questions become approved answers for the next form."""
    for f in fields:
        value, source = f.get("value"), f.get("source") or ""
        if value in (None, "") or f.get("kind") in ("file", "checkbox", "unknown"):
            continue
        if not (f.get("edited") or f.get("guessed")) or source.startswith("profile:") or source == "eeo":
            continue
        key = normalize_question(f.get("label") or "")
        if not key or len(key) > 500:
            continue
        row = scoped(db.query(ApplyAnswer), ApplyAnswer, user).filter_by(normalized_question=key).one_or_none()
        if row is None:
            row = ApplyAnswer(user_id=user.id, normalized_question=key)
            db.add(row)
        row.question_text, row.answer_text, row.approved = f["label"][:500], value, True


def approve(db: Session, user: User, draft_id: int, revision: int) -> dict:
    service.lock_user(db, user)
    d = _owned(db, user, draft_id, lock=True)
    if d.status not in ("review", "approved"):
        raise _err(409, "NOT_READY", "This draft isn't ready for approval.")
    if revision != d.revision:
        raise _err(409, "STALE", "The draft changed. Reload it and try again.")
    fields = _fields(d)
    missing = missing_required(fields)
    if missing:
        raise _err(422, "ANSWERS_MISSING", "Answer every required question first: " + "; ".join(missing[:5]))
    if not d.resume_kind:
        snapshot_resume(db, user, d)
    now = datetime.utcnow()
    d.status, d.approved_revision, d.approved_at = "approved", d.revision, now
    d.expires_at = now + timedelta(hours=settings.apply_approval_hours)
    _save_answers(db, user, fields)
    db.commit()
    return to_ui(d, _job(db, d))


# ── send ─────────────────────────────────────────────────────────────────────────────────────────────────

def queue_requested(db: Session, user: User, d: ApplyDraft) -> None:
    """Continue the student's request for this job under the caller's user and draft locks."""
    now = datetime.utcnow()
    d.notice_pending = False
    d.approved_at, d.approved_revision = d.requested_at, d.revision
    d.expires_at = now + timedelta(hours=settings.apply_approval_hours)
    try:
        policy.check(db, user, d, now)
        _reserve_submission(db, user, d)
        db.commit()
    except HTTPException as exc:
        # Retain newly supplied answers even if the application is blocked by preferences or balance.
        d.status, d.credits_charged = "failed", 0
        d.notice_pending = notify.defer_to_api(d)
        d.error = exc.detail.get("message", "Could not start the application.") if isinstance(exc.detail, dict) else str(exc.detail)
        db.commit()
        return
    handoff.publish(d, "submitting")


def _check_approved(db: Session, user: User, d: ApplyDraft, revision: int) -> None:
    if d.status != "approved" or d.approved_revision != d.revision or revision != d.revision:
        raise _err(409, "NOT_APPROVED", "Approve the current answers before sending.")
    now = datetime.utcnow()
    if d.expires_at is None or d.expires_at <= now:
        raise _err(409, "APPROVAL_EXPIRED", "Your approval expired. Check the answers and approve again.")
    policy.check(db, user, d, now)
    if not d.resume_kind:
        raise _err(409, "REAPPROVE", "Approve again to save the attachment for this draft.")


def _reserve_submission(db: Session, user: User, d: ApplyDraft) -> None:
    cost = CREDIT_COSTS["auto_apply"]
    d.status, d.credits_charged, d.error = "submitting", cost, None
    deduct_credits(db, user.id, cost, action="auto_apply", reference_id=f"apply_draft:{d.id}", commit=False)
    # Production sessions disable autoflush. The next draft's policy check must count this reservation.
    db.flush()


def request_submit(db: Session, user: User, draft_id: int, revision: int, confirm: bool) -> dict:
    if confirm is not True:
        raise _err(422, "CONFIRM_REQUIRED", "Confirm that you want this application sent.")
    service.lock_user(db, user)
    d = _owned(db, user, draft_id, lock=True)
    try:
        _check_approved(db, user, d, revision)
    except HTTPException as exc:
        if exc.detail.get("code") in ("APPROVAL_EXPIRED", "CONSENT_REQUIRED", "REAPPROVE"):
            _clear_approval(d)
            db.commit()
        raise
    try:
        _reserve_submission(db, user, d)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    if not _dispatch_submission(db, d):
        raise _err(503, "BUSY", "Couldn't start sending. Nothing was sent and your credits are back.")
    return to_ui(d, _job(db, d))


def request_batch_submit(db: Session, user: User, items: list[BatchDraftInput], expected_credits: int, confirm: bool) -> dict:
    """Reserve the selected revisions as a unit. After commit, dispatch each reserved application once."""
    if confirm is not True:
        raise _err(422, "CONFIRM_REQUIRED", "Confirm the applications you want to send.")
    if expected_credits != len(items) * CREDIT_COSTS["auto_apply"]:
        raise _err(409, "PRICE_CHANGED", "The credit total changed. Review the current total and confirm again.")
    service.lock_user(db, user)
    reserved = {}
    started = (*SENDING, "submitted", "unverified", "failed")
    try:
        for item in items:
            # Approval and editing take the same user lock. Skipping a started draft must
            # not wait on a worker that is recording a refund for it.
            d = _owned(db, user, item.draftId)
            if d.status in started and d.revision == d.approved_revision == item.revision:
                continue  # replay of an approved revision that was already queued or processed
            try:
                _check_approved(db, user, d, item.revision)
                _reserve_submission(db, user, d)
            except HTTPException as exc:
                if exc.status_code == 402:
                    raise _err(402, "CREDITS_REQUIRED", "You don't have enough credits for the selected applications.") from exc
                label = " at ".join(value for value in (d.title, d.company) if value) or f"Application {d.id}"
                raise _err(exc.status_code, exc.detail["code"], f"{label} — {exc.detail['message']}") from exc
            reserved[d.id] = d
        db.commit()
    except HTTPException:
        db.rollback()
        raise

    results, credits = [], 0
    for item in items:
        draft = reserved.get(item.draftId)
        if draft is None:
            status = "already_started"
        elif _dispatch_submission(db, draft):
            status = "queued"
            credits += CREDIT_COSTS["auto_apply"]
        else:
            status = "queue_failed"
        results.append({"draftId": item.draftId, "status": status})
    return {"items": results, "creditsReserved": credits}


def _dispatch_submission(db: Session, draft: ApplyDraft) -> bool:
    if handoff.publish(draft, "submitting"):
        return True
    return not _recover_dispatch(db, draft, "approved")


def _recover_dispatch(db, draft, status):
    # A broker error can occur after delivery. Only roll back a send the worker has not claimed.
    user = db.get(User, draft.user_id)
    if user is None:
        return False
    service.lock_user(db, user)
    recovered = db.execute(update(ApplyDraft).where(
        ApplyDraft.id == draft.id, ApplyDraft.status == "submitting"
    ).values(status=status, error="Couldn't queue the send.")).rowcount
    if recovered:
        _refund(db, draft, "Could not queue the send")
    db.commit()
    return bool(recovered)


def cancel(db: Session, user: User, draft_id: int) -> None:
    service.lock_user(db, user)
    d = _owned(db, user, draft_id, lock=True)
    if d.status in (*SENDING, "submitted", "unverified"):
        raise _err(409, "NOT_CANCELLABLE", "This application is being sent or was sent.")
    db.delete(d)
    db.commit()


# ── results from the worker ──────────────────────────────────────────────────────────────────────────────

def store_read(db: Session, d: ApplyDraft, report, snapshot=None, *, lease=None) -> bool:
    """Save a dry-run report as the draft's fields (``forms.dry_run.Report``)."""
    user = db.get(User, d.user_id)
    service.lock_user(db, user)
    db.refresh(d, with_for_update=True)
    if d.status != "reading" or (lease is not None and d.updated_at != lease):
        db.commit()
        return False
    if snapshot is not None:
        d.resume_bytes, d.resume_kind, d.resume_sha256 = snapshot.resume_bytes, snapshot.resume_kind, snapshot.resume_sha256
    if not report.ok:
        # Never mark a shared listing expired on a blocked page or a failed third-party redirect.
        if report.error == portals.CLOSED and d.job_id and d.portal in portals.SUBMITTABLE:
            db.execute(update(Job).where(Job.id == d.job_id, Job.url == d.url, Job.expired_at.is_(None))
                       .values(expired_at=datetime.utcnow()))
        d.status, d.error = "failed", (report.error or "The form could not be read.")[:500]
        d.notice_pending = notify.defer_to_api(d)
        db.commit()
        return True
    fields = []
    for f in report.fields:
        item = asdict(f)
        if f.kind == "file" and f.value and f.source == "profile:resume":
            item["value"] = RESUME_MARK
        if d.requested_at and (item.get("guessed") or item["status"] != "filled"):
            item.update(value=None, guessed=False, status="ask" if f.required else "skipped")
        item["edited"] = False
        fields.append(item)
    d.fields, d.signature = json.dumps(fields), report.signature
    d.status, d.error = "review", None
    d.revision += 1
    if d.requested_at and fields and report.signature:
        if not missing_required(fields):
            queue_requested(db, user, d)
            return True
        d.status = "awaiting_answers"
    elif d.requested_at:
        d.status, d.error = "failed", "No usable employer form was found."
    d.notice_pending = notify.defer_to_api(d)
    db.commit()
    return True


def fields_to_send(d: ApplyDraft, resume_path: str) -> list[dict]:
    return [{**f, "value": resume_path or None} if f.get("value") == RESUME_MARK and f.get("kind") == "file" else f
            for f in _fields(d)]


def _refund(db: Session, d: ApplyDraft, why: str) -> None:
    if d.credits_charged:
        amount, d.credits_charged = d.credits_charged, 0
        add_credits(db, d.user_id, amount, action="auto_apply_refund", reference_id=f"apply_draft:{d.id}", notes=why[:200])


def record_applied(db: Session, d: ApplyDraft, now: datetime) -> None:
    """Mark the job applied and add an Applications card (a pasted link without a catalog job gets the card only;
    each draft reaches here once, and a second draft for a link already sent is refused as ALREADY_APPLIED)."""
    job = db.get(Job, d.job_id) if d.job_id else None
    if job is not None:
        row = db.query(UserJob).filter_by(user_id=d.user_id, job_id=job.id).one_or_none()
        if row is None:
            row = UserJob(user_id=d.user_id, job_id=job.id)
            db.add(row)
        row.applied_at = row.applied_at or now
        if db.query(Application.id).filter_by(user_id=d.user_id, job_id=job.id).first() is not None:
            return
    db.add(Application(
        user_id=d.user_id, job_id=job.id if job else None, company=(job.company if job else None) or d.company or "Unknown employer",
        position=(job.title if job else None) or d.title or "Job application", kanban_stage="applied", status="applied",
        source="auto_apply", applied_at=now, created_at=now, updated_at=now,
        notes="Sent by Jingalala at your request." + ("" if job else f" Link: {d.url}"),
    ))


def _with_questions(d: ApplyDraft, questions: list[dict]) -> str:
    """A Workday page's questions first, then earlier answers on this draft (kept for the next send)."""
    asked = {normalize_question(q.get("label") or "") for q in questions}
    kept = [f for f in _fields(d) if f.get("value") not in (None, "") and normalize_question(f.get("label") or "") not in asked]
    rows = [{**q, "edited": False} for q in questions]
    return json.dumps(rows + kept)


def answers_for_send(d: ApplyDraft) -> tuple[dict[str, str], set[str]]:
    """The candidate's approved values on this draft: answers by question, and the agreement boxes they ticked."""
    answers, agreed = {}, set()
    for f in _fields(d):
        value, kind = f.get("value"), f.get("kind")
        if value in (None, "") or kind in ("file", "unknown"):
            continue
        if kind == "checkbox" and len(f.get("options") or []) <= 1:
            agreed.add(f.get("label") or "")
        else:
            answers[f.get("label") or ""] = value
    return answers, agreed


def finish(db: Session, d: ApplyDraft, status: str, detail: str = "", receipt: dict | None = None,
           questions: list[dict] | None = None, final_page: dict | None = None) -> None:
    """Record a send result. Only ``submitted`` keeps the credits; nothing here sends again.

    ``needs`` (Workday): a page asked something unanswered, so nothing on it was saved; the draft goes back
    to ``review`` holding that page's ``questions``.
    """
    service.lock_user(db, db.get(User, d.user_id))
    db.refresh(d, with_for_update=True)
    if d.status not in SENDING:
        db.commit()
        return
    now = datetime.utcnow()
    if status in ("submitted", "unverified"):    # the page after the click, kept as the candidate's record
        proof.store(db, d, final_page)
    if status in ("submitted", "unverified"):
        d.receipt = json.dumps(receipt or {})
    if status == "submitted":
        d.status, d.submitted_at, d.error = "submitted", now, None
        d.notice_pending = notify.defer_to_api(d)
        record_applied(db, d, now)
        db.commit()
        return
    if status == "needs":
        d.status, d.fields, d.signature = ("awaiting_answers" if d.requested_at else "review"), _with_questions(d, questions or []), None
        d.revision += 1
        _clear_approval(d)
    elif status == "changed" and d.requested_at and d.revision > 1:
        d.status = "failed"
    elif status == "changed":                    # read the new form; the candidate reviews it again
        d.reader_claims = 0
        d.status, d.signature, d.fields = "reading", None, "[]"
        d.revision += 1
        _clear_approval(d)
    else:
        d.status = "unverified" if status == "unverified" else "failed"
    d.error = (detail or "Nothing was sent.")[:500]
    d.notice_pending = notify.defer_to_api(d)
    _refund(db, d, d.error)
    db.commit()
    if status == "changed" and d.status == "reading":
        handoff.publish(d, "reading")
