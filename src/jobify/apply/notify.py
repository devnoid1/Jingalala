"""Emails that tell the candidate what happened to an application Jingalala is sending for them.

Owner's decision (2026-12-04): a Workday application is sent after one approval with no page-by-page review,
so the candidate is told when the send starts ("being submitted") and how it ended. Best effort: sent
through the inbox SMTP only when it is configured, only to the candidate's own real address (never a
placeholder), and a failure never touches the application. The email names the employer and links to the
draft; it never carries answers or the portal password.
"""

from __future__ import annotations

import json
import logging
from email.message import EmailMessage
from email.utils import make_msgid

from sqlalchemy import update
from sqlalchemy.orm import Session

from src.core.auth.supabase_auth import is_placeholder_email
from src.core.config import settings
from src.core.models import Job, User
from src.core.models.apply import ApplyDraft
from src.jobify.mail import inbox

log = logging.getLogger(__name__)

RESULT = {
    "submitted": ("Your application to {company} was submitted",
                  "Jingalala submitted your application for {title} at {company}. The employer confirmed receipt."),
    "unverified": ("Check your application to {company}",
                   "Jingalala could not verify delivery of your application for {title} at {company}. "
                   "Check your email from {company} before trying again. Your credits are back."),
    "review": ("{company} asks a question only you can answer",
               "Workday's application for {title} at {company} asks something Jingalala has no answer for. "
               "Nothing on that page was saved and your credits are back. Answer it, then send again."),
    "awaiting_answers": ("Your application to {company} needs an answer",
                         "Answer the questions below using the private application link. "
                         "Jingalala will save reusable answers to your profile and continue your application."),
    "failed": ("Your application to {company} wasn't sent",
               "Jingalala couldn't finish your application for {title} at {company}. Your credits are back."),
}


def _names(db: Session, d: ApplyDraft) -> dict:
    job = db.get(Job, d.job_id) if d.job_id else None
    return {"company": (job.company if job else "") or d.company or "the employer",
            "title": (job.title if job else "") or d.title or "the role"}


def _send(user: User | None, subject: str, body: str, d: ApplyDraft) -> bool:
    if user is None or not user.email or is_placeholder_email(user.email) or not inbox.sending_configured():
        return False
    try:
        msg = EmailMessage()
        msg["From"] = f"Jingalala <noreply@{settings.inbox_domain}>"
        msg["To"] = user.email
        msg["Subject"] = subject[:200]
        msg["Message-ID"] = make_msgid(domain=settings.inbox_domain)
        link = f"{settings.frontend_url.rstrip('/')}/app/apply/{d.id}"
        msg.set_content(f"{body}\n\nOpen it in Jingalala: {link}\n")
        inbox._smtp_send(msg)
        return True
    except Exception:
        log.warning("apply notification failed for draft %s", d.id, exc_info=True)
        return False


def being_submitted(db: Session, d: ApplyDraft, user: User | None) -> bool:
    n = _names(db, d)
    return _send(user, f"Your application to {n['company']} is being submitted",
                 f"Jingalala is submitting your application for {n['title']} at {n['company']} now. "
                 "We'll email you again when it's done.", d)


def result(db: Session, d: ApplyDraft, user: User | None) -> bool:
    if d.status not in RESULT:
        return False
    subject, body = RESULT[d.status]
    n = _names(db, d)
    message = body.format(**n)
    if d.status == "awaiting_answers":
        questions = [f["label"] for f in json.loads(d.fields) if f.get("required") and not f.get("value")]
        message += "\n\n" + "\n".join(f"- {label}" for label in questions)
    return _send(user, subject.format(**n), message, d)


def defer_to_api(d: ApplyDraft) -> bool:
    """For split deployments, commit an owner-only notification alongside the result.

    Only defer when SMTP is absent, never on ambiguous transport errors. A pending
    notice concerns this state only and is discarded when the candidate answers.
    """
    return bool(d.requested_at and d.status in RESULT and not inbox.sending_configured())


def claim_notice(db: Session, d: ApplyDraft, user: User) -> bool:
    """At most one logged-in session may request delivery to the account address."""
    if not d.notice_pending or d.status not in RESULT or not inbox.sending_configured():
        return False
    status, revision = d.status, d.revision
    changed = db.execute(update(ApplyDraft).where(
        ApplyDraft.id == d.id, ApplyDraft.user_id == user.id, ApplyDraft.notice_pending.is_(True),
        ApplyDraft.status == d.status, ApplyDraft.revision == d.revision, ApplyDraft.requested_at.is_not(None),
    ).values(notice_pending=False)).rowcount
    db.commit()
    return bool(changed and d.status == status and d.revision == revision)
