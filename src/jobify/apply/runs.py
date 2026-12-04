"""The two browser jobs behind a draft, run by the worker (``src/workers/apply.py``), never by the API.

``prepare`` reads and fills the form in a dry run and stores what it found for review. ``submit``
sends the approved values once. Both build a fresh resume PDF from the user's Resume profile in a
temp folder and delete it afterwards. Neither raises: a failure is written onto the draft (and the
credits restored by ``drafts.finish``).
"""

from __future__ import annotations

import logging
import shutil
import tempfile
import time

from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.models import User
from src.core.models.apply import ApplyDraft, PortalAccount

from . import accounts, drafts, notify
from . import candidate as candidate_mod

log = logging.getLogger(__name__)


def _engines():
    """The browser modules, imported here so the API process never loads Playwright."""
    from .forms import dry_run, submit
    from .forms.answers import default_matcher

    return dry_run, submit, default_matcher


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


def _send_workday(db: Session, d: ApplyDraft, user: User, resume: str):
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
        out = engine.apply(d.url, cand, login, agreed=agreed, wait_for_link=_link_waiter(db, account))
    finally:
        if login.status != account.status:
            accounts.mark(db, account, login.status)
    status = "unverified" if out.status == "failed" and out.clicked else out.status
    return status, out.detail, out.receipt, out.questions, getattr(out, "proof", {})


def prepare(db: Session, draft_id: int) -> str:
    d = db.get(ApplyDraft, draft_id)
    if d is None or d.status != "reading":
        return "skipped"
    folder = tempfile.mkdtemp(prefix="jg-apply-")
    try:
        user = db.get(User, d.user_id)
        resume = candidate_mod.resume_pdf(candidate_mod.resume_for(db, user, d.job_id, d.resume_choice)[0], folder)
        cand = candidate_mod.build(db, user, resume)
        dry_run, _, default_matcher = _engines()
        report = dry_run.run(d.url, cand, matcher=default_matcher(cand.answers))
        drafts.store_read(db, d, report)
    except Exception as exc:                                    # the draft carries the error
        log.warning("apply prepare %s failed: %s", draft_id, exc)
        db.rollback()
        d = db.get(ApplyDraft, draft_id)
        if d is not None and d.status == "reading":
            d.status, d.error = "failed", "The form could not be read. Try again later."
            db.commit()
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return d.status if d is not None else "missing"


def submit(db: Session, draft_id: int) -> str:
    d = db.get(ApplyDraft, draft_id)
    if d is None or d.status != "submitting":
        return "skipped"                                        # never a second send
    d.status = "sending"                                        # a redelivered task stops at the check above
    db.commit()
    folder = tempfile.mkdtemp(prefix="jg-apply-")
    try:
        user = db.get(User, d.user_id)
        resume = candidate_mod.resume_pdf(candidate_mod.resume_for(db, user, d.job_id, d.resume_choice)[0], folder)
        if d.portal == "workday":
            notify.being_submitted(db, d, user)
            status, detail, receipt, questions, final_page = _send_workday(db, d, user, resume)
            drafts.finish(db, d, status, detail, receipt, questions=questions, final_page=final_page)
            notify.result(db, d, user)
        else:
            _, submit_mod, _ = _engines()
            out = submit_mod.send(d.url, drafts.fields_to_send(d, resume), d.signature or "")
            status = out.status
            if status == "failed" and out.clicked:              # pressed, then broke: it may have arrived
                status = "unverified"
            drafts.finish(db, d, status, out.detail, out.receipt, final_page=getattr(out, "proof", {}))
    except Exception as exc:
        log.warning("apply submit %s failed: %s", draft_id, exc)
        db.rollback()
        d = db.get(ApplyDraft, draft_id)
        if d is not None:
            # Whether the click happened is unknown here, so never "failed": the candidate checks first.
            drafts.finish(db, d, "unverified", "Something went wrong while sending. Check your email from the employer.")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return d.status if d is not None else "missing"
