"""The two browser jobs behind a draft, run by the worker (``src/workers/apply.py``), never by the API.

``prepare`` reads and fills the form in a dry run and stores what it found for review. ``submit``
sends the approved values once. The preview freezes the PDF used for submission. Neither raises: a failure is written onto the draft (and the
credits restored by ``drafts.finish``).
"""

from __future__ import annotations

import hashlib
import logging
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.models import User
from src.core.models.apply import ApplyDraft, PortalAccount

from . import accounts, application_code, drafts, handoff, notify, policy, service
from . import candidate as candidate_mod

log = logging.getLogger(__name__)


def _engines():
    """The browser modules, imported here so the API process never loads Playwright."""
    from .forms import dry_run, submit
    from .forms.answers import default_matcher

    return dry_run, submit, default_matcher


def _form_sender(portal):
    if portal == "employer":
        from .forms import employer

        return employer
    return _engines()[1]


def _workday_engine():
    from .forms import workday_apply

    return workday_apply


def _link_waiter(db: Session, account: PortalAccount, poll_s: float = 5.0):
    """Poll the candidate's inbox for the portal's verification link, for at most ``APPLY_VERIFY_WAIT_S``."""
    since = account.created_at

    def wait() -> str | None:
        deadline = time.monotonic() + settings.apply_verify_wait_s
        while True:
            link = accounts.verification_link(db, account, since)
            if link or time.monotonic() >= deadline:
                return link
            time.sleep(poll_s)
    return wait


def _send_workday(db: Session, d: ApplyDraft, user: User, resume: str, authorize):
    """Create or sign in to the Workday login, fill every page and submit (``forms.workday_apply``)."""
    account = (db.query(PortalAccount)
               .filter_by(user_id=d.user_id, portal="workday", site=accounts.site_key(d.url)).one_or_none())
    if account is None:
        return "failed", "Your Workday login for this employer is missing. Nothing was sent.", {}, [], {}
    engine = _workday_engine()
    cand = candidate_mod.build(db, user, resume)
    answers, agreed = drafts.answers_for_send(d)
    cand.answers.update(answers)
    login = engine.Login(account.login_email, accounts.password_of(account), account.status)
    try:
        out = engine.apply(d.url, cand, login, agreed=agreed, wait_for_link=_link_waiter(db, account), authorize=authorize)
    finally:
        if login.status != account.status:
            accounts.mark(db, account, login.status)
    status = "unverified" if out.status == "failed" and out.clicked else out.status
    return status, out.detail, out.receipt, out.questions, getattr(out, "proof", {})


def prepare(db: Session, draft_id: int, version: str | None = None) -> str:
    lease = handoff.claim(db, draft_id, "reading", version)
    if lease is None:
        return "skipped"
    d = db.get(ApplyDraft, draft_id)
    if d is None or d.status != "reading":
        return "skipped"
    folder = tempfile.mkdtemp(prefix="jg-apply-")
    try:
        user = db.get(User, d.user_id)
        snapshot = ApplyDraft(job_id=d.job_id, resume_choice=d.resume_choice)
        drafts.snapshot_resume(db, user, snapshot)
        resume = _attachment(snapshot, folder)
        cand = candidate_mod.build(db, user, resume)
        if d.portal == "employer":
            from .forms import employer

            report = employer.preview(d.url, cand)
        else:
            dry_run, _, default_matcher = _engines()
            report = dry_run.run(d.url, cand, matcher=None if d.requested_at else default_matcher(cand.answers),
                                 inspect_only=bool(d.requested_at))
        if drafts.store_read(db, d, report, snapshot, lease=lease) and d.requested_at and d.status in ("failed", "awaiting_answers"):
            notify.result(db, d, user)
    except Exception as exc:                                    # the draft carries the error
        log.warning("apply prepare %s failed: %s", draft_id, exc)
        db.rollback()
        d = db.get(ApplyDraft, draft_id)
        changed = db.execute(update(ApplyDraft).where(
            ApplyDraft.id == draft_id, ApplyDraft.status == "reading", ApplyDraft.updated_at == lease
        ).values(status="failed", error="The form could not be read. Try again later.",
                 notice_pending=bool(d is not None and d.requested_at and not notify.inbox.sending_configured()))).rowcount
        db.commit()
        if changed and d is not None and d.requested_at:
            notify.result(db, d, db.get(User, d.user_id))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return d.status if d is not None else "missing"


def _attachment(d, folder):
    if not d.resume_bytes:
        if d.resume_sha256:
            raise ValueError("Missing saved resume")
        return ""
    if hashlib.sha256(d.resume_bytes).hexdigest() != d.resume_sha256:
        raise ValueError("Saved resume does not match its fingerprint")
    path = Path(folder) / "Resume.pdf"
    path.write_bytes(d.resume_bytes)
    return str(path)


def submit(db: Session, draft_id: int, version: str | None = None) -> str:
    lease = handoff.claim(db, draft_id, "submitting", version)
    if lease is None:
        return "skipped"
    d = db.get(ApplyDraft, draft_id)
    folder = tempfile.mkdtemp(prefix="jg-apply-")
    try:
        user = db.get(User, d.user_id)

        def authorize():
            # Reload across slow browser steps. Never hold a database lock while waiting for a portal.
            db.expire_all()
            service.lock_user(db, user)
            if d.status != "sending" or d.attempted_at != lease or not d.resume_kind:
                raise HTTPException(409, {"message": "The draft needs a fresh review."})
            policy.check(db, user, d, datetime.utcnow())
            db.commit()

        authorize()
        resume = _attachment(d, folder)
        if d.portal == "workday":
            if not d.requested_at:
                notify.being_submitted(db, d, user)
            status, detail, receipt, questions, final_page = _send_workday(db, d, user, resume, authorize)
            drafts.finish(db, d, status, detail, receipt, questions=questions, final_page=final_page)
        else:
            submit_mod = _form_sender(d.portal)
            out = submit_mod.send(d.url, drafts.fields_to_send(d, resume), d.signature or "", authorize=authorize,
                                  application_code=application_code.provider(d))
            status = out.status
            if status == "failed" and out.clicked:              # pressed, then broke: it may have arrived
                status = "unverified"
            drafts.finish(db, d, status, out.detail, out.receipt, final_page=getattr(out, "proof", {}))
    except HTTPException as exc:
        db.rollback()
        d = db.get(ApplyDraft, draft_id)
        if d is not None:
            message = exc.detail.get("message") if isinstance(exc.detail, dict) else str(exc.detail)
            drafts.finish(db, d, "failed", message)
    except Exception as exc:
        log.warning("apply submit %s failed: %s", draft_id, exc)
        db.rollback()
        d = db.get(ApplyDraft, draft_id)
        if d is not None:
            # Whether the click happened is unknown here, so never "failed": the candidate checks first.
            drafts.finish(db, d, "unverified", "Something went wrong while sending. Check your email from the employer.")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if d is not None and (d.requested_at or d.portal == "workday"):
        notify.result(db, d, db.get(User, d.user_id))
    return d.status if d is not None else "missing"
