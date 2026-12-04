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

from sqlalchemy.orm import Session

from src.core.models import User
from src.core.models.apply import ApplyDraft

from . import candidate as candidate_mod
from . import drafts

log = logging.getLogger(__name__)


def _engines():
    """The browser modules, imported here so the API process never loads Playwright."""
    from .forms import dry_run, submit
    from .forms.answers import default_matcher

    return dry_run, submit, default_matcher


def prepare(db: Session, draft_id: int) -> str:
    d = db.get(ApplyDraft, draft_id)
    if d is None or d.status != "reading":
        return "skipped"
    folder = tempfile.mkdtemp(prefix="jg-apply-")
    try:
        user = db.get(User, d.user_id)
        resume = candidate_mod.resume_pdf(candidate_mod.resume_data(db, user), folder)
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
        resume = candidate_mod.resume_pdf(candidate_mod.resume_data(db, user), folder)
        _, submit_mod, _ = _engines()
        out = submit_mod.send(d.url, drafts.fields_to_send(d, resume), d.signature or "")
        status = out.status
        if status == "failed" and out.clicked:                  # pressed, then broke: it may have arrived
            status = "unverified"
        drafts.finish(db, d, status, out.detail, out.receipt)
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
