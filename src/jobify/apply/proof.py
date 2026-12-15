"""Proof that an application reached the employer: the final page, and the employer's confirmation email.

Two kinds of proof, both shown on the draft:

- **The final page.** After the one click on submit, the worker keeps a small JPEG of the visible page and
  the start of its text (``forms.submit.capture_proof``), whatever the result. ``GET /drafts/{id}/proof``
  serves the image to its owner only.
- **The confirmation email.** Workday logins use the candidate's Jingalala inbox address, so the
  employer's "we received your application" email lands there. ``confirm_from_email`` runs for every
  message the inbox stores: a sender that failed authentication is ignored; otherwise the email must say it
  confirms an application and name the employer of one of the candidate's own drafts sent in the last
  ``WINDOW`` days. Then an ``unverified`` draft becomes ``submitted`` (the credits restored earlier stay
  restored: nothing is charged after the fact) and a ``submitted`` one gets the email as extra proof.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, object_session

from src.api.contract import scoped
from src.core.models import Job, User
from src.core.models.apply import ApplyDraft, ApplyProof
from src.jobify.jobs.logos import company_key

from .forms import portals

log = logging.getLogger(__name__)

WINDOW = timedelta(days=14)
CONFIRMS = re.compile(
    r"thank(s| you)[^.\n]{0,40}(appl(y|ying|ication)|interest)"
    r"|application (was |has been )?(received|submitted|complete)"
    r"|we('ve| have) (received|got) your application"
    r"|(received|receipt of) your application"
    r"|successfully (submitted|applied)",
    re.I,
)


def store(db: Session, d: ApplyDraft, proof: dict | None) -> None:
    """Keep the final page for ``d`` (the caller commits). An empty proof stores nothing."""
    if not proof or not (proof.get("image") or proof.get("text")):
        return
    row = db.query(ApplyProof).filter_by(draft_id=d.id, user_id=d.user_id).one_or_none()
    if row is None:
        row = ApplyProof(draft_id=d.id, user_id=d.user_id)
        db.add(row)
    row.image, row.page_text = proof.get("image"), (proof.get("text") or "")[:2000]


def has_proof(d: ApplyDraft) -> bool:
    db = object_session(d)
    """The UI uses this flag to request a JPEG. A text-only receipt has no screenshot."""
    return bool(db and d.id and db.query(ApplyProof.id).filter_by(draft_id=d.id, user_id=d.user_id)
                .filter(func.length(ApplyProof.image) > 0).first())


def image(db: Session, user: User, draft_id: int) -> bytes:
    d = scoped(db.query(ApplyDraft), ApplyDraft, user).filter(ApplyDraft.id == draft_id).one_or_none()
    row = db.query(ApplyProof).filter_by(draft_id=d.id, user_id=d.user_id).one_or_none() if d else None
    if row is None or not row.image:
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "No screenshot for this application."})
    return row.image


def _names_employer(company: str, haystack: str) -> bool:
    key = company_key(company or "")
    if len(key) < 4:                                       # "Box" would match too much text
        return False
    return key in company_key(haystack)


def _employer(db: Session, d: ApplyDraft) -> str:
    job = db.get(Job, d.job_id) if d.job_id else None
    return (job.company if job else None) or d.company or ""


def _matches(db, draft, row, text, who):
    if not row.received_at or row.received_at < (draft.attempted_at or draft.created_at):
        return False
    if not _names_employer(_employer(db, draft), who):
        return False
    job = db.get(Job, draft.job_id) if draft.job_id else None
    domains = {
        "workday": ("myworkday.com", "myworkdayjobs.com", "workday.com"),
        "greenhouse": ("greenhouse.io",), "lever": ("lever.co",), "ashby": ("ashbyhq.com",),
    }.get(draft.portal, ())
    if job and job.company_domain:
        domains += (job.company_domain.lower(),)
    sender = (row.sender_email or "").lower().rsplit("@", 1)[-1]
    if not any(sender == domain or sender.endswith("." + domain) for domain in domains):
        return False
    _, path = portals.identity(draft.url)
    reference = path.rsplit("/", 1)[-1]
    if draft.portal == "workday":
        reference = reference.rsplit("_", 1)[-1]
    return bool(reference and re.search(r"(?<![\w-])" + re.escape(reference) + r"(?![\w-])", text, re.I))


def confirm_from_email(db: Session, user_id: int, row) -> ApplyDraft | None:
    """Match one stored inbox message to a sent draft of this user; return the draft it confirmed."""
    try:
        if row is None or row.sender_verified is not True or (row.direction or "in") != "in":
            return None
        text = " ".join(x or "" for x in (row.subject, row.body_text or row.snippet))
        if not CONFIRMS.search(text):
            return None
        since = datetime.utcnow() - WINDOW
        drafts = (db.query(ApplyDraft).filter(ApplyDraft.user_id == user_id,
                                              ApplyDraft.status.in_(("unverified", "submitted")),
                                              ApplyDraft.updated_at >= since)
                  .order_by(ApplyDraft.updated_at.desc()).with_for_update().all())
        who = " ".join(x or "" for x in (row.sender_name, row.sender_email, row.subject, row.body_text or row.snippet))
        hits = [d for d in drafts if _matches(db, d, row, text, who)]
        if len(hits) != 1:        # none, or more than one employer: never guess
            return None
        d = hits[0]
        receipt = json.loads(d.receipt) if d.receipt else {}
        receipt["email"] = {"subject": (row.subject or "")[:200], "from": (row.sender_email or "")[:200],
                            "at": (row.received_at or datetime.utcnow()).isoformat()}
        newly_confirmed = d.status == "unverified"
        if newly_confirmed:
            from . import drafts  # drafts imports this module

            now = datetime.utcnow()
            d.status, d.submitted_at, d.error = "submitted", now, None
            drafts.record_applied(db, d, now)
        d.receipt = json.dumps(receipt)
        db.commit()
        if newly_confirmed and d.requested_at:
            from src.core.models import User

            from . import notify

            notify.result(db, d, db.get(User, user_id))
        return d
    except Exception:
        log.warning("apply confirmation check failed for user %s", user_id, exc_info=True)
        db.rollback()
        return None
