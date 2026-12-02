"""Deliver explicitly confirmed employer forms and record verifiable receipts."""

from datetime import datetime

import httpx
from fastapi import HTTPException
from sqlalchemy import or_

from src.core.config import settings
from src.core.database import SessionLocal
from src.core.models.apply import ApplyRun
from src.jobify.apply import greenhouse, submission
from src.workers.app import app

REVIEW_AGAIN = "The employer form changed. Review the current questions before submitting."
UNCERTAIN = "Greenhouse did not confirm receipt. Check the employer portal before applying again."


def submit_run(db, run_id: int, client: httpx.Client) -> None:
    run, user = submission.locked_run(db, run_id)
    if run is None or run.state != "queued":
        return
    try:
        posting = submission.authorize_for_worker(db, user, run)
    except HTTPException as exc:
        submission.fail(db, run, submission.error_message(exc))
        return
    key = settings.apply_greenhouse_keys.get(posting.board)
    if not key or not key.get_secret_value():
        submission.fail(db, run, "The employer integration is unavailable.")
        return
    db.rollback()
    try:
        current_form = greenhouse.read_form(client, posting)
    except greenhouse.FormUnavailableError:
        run, _ = submission.locked_run(db, run_id)
        if run is not None and run.state == "queued":
            submission.fail(db, run, "The employer form could not be checked before submission.")
        return

    run, user = submission.locked_run(db, run_id)
    if run is None or run.state != "queued":
        return
    try:
        if submission.authorize_for_worker(db, user, run) != posting:
            submission.fail(db, run, REVIEW_AGAIN, needs_review=True)
            return
        values = submission.begin_attempt(db, run, current_form)
    except HTTPException as exc:
        submission.fail(db, run, submission.error_message(exc))
        return
    if values is None:
        submission.fail(db, run, REVIEW_AGAIN, needs_review=True)
        return
    # The attempt marker is durable before I/O. Reacquire the locks and hold them
    # across the POST so a completed revocation or posting change cannot race the send.
    run, user = submission.locked_run(db, run_id)
    if run is None or run.state != "sending":
        return
    try:
        if submission.authorize_for_worker(db, user, run, lock_posting=True) != posting:
            raise HTTPException(409, REVIEW_AGAIN)
    except HTTPException as exc:
        run.submit_attempted_at = None  # This worker knows it never started the POST.
        submission.fail(db, run, submission.error_message(exc))
        return
    try:
        receipt = greenhouse.send_application(client, posting, key.get_secret_value(), current_form, values)
    except httpx.HTTPError:
        receipt = {"accepted": False, "status": None, "reference": None}
    if receipt["accepted"]:
        submission.record_proof(db, run, user, posting, receipt)
    else:
        status = receipt["status"]
        rejected = status in {400, 401, 403, 404, 422, 429}
        message = "Greenhouse rejected the request. Check the employer posting." if rejected else UNCERTAIN
        submission.fail(db, run, message, uncertain=not rejected)


@app.task(name=submission.RUN_TASK, soft_time_limit=45, time_limit=60, ignore_result=True)
def submit_application(run_id: int) -> None:
    with SessionLocal() as db, httpx.Client(timeout=10) as client:
        submit_run(db, run_id, client)


@app.task(name="src.tasks.expire_apply_runs", ignore_result=True)
def expire_apply_runs() -> None:
    """Release credits from expired approvals and interrupted external attempts."""
    now = datetime.utcnow()
    deadline = now - submission.SUBMIT_TIMEOUT

    def overdue():
        return or_(
            (ApplyRun.state == "queued") & (ApplyRun.expires_at <= now),
            (ApplyRun.state == "sending") & (ApplyRun.submit_attempted_at <= deadline),
        )

    with SessionLocal() as db:
        ids = [row.id for row in db.query(ApplyRun.id).filter(overdue()).order_by(ApplyRun.id).limit(100).all()]
        db.rollback()
        for run_id in ids:
            run, _ = submission.locked_run(db, run_id)
            if run is not None and db.query(ApplyRun.id).filter(ApplyRun.id == run.id, overdue()).scalar():
                uncertain = run.state == "sending"
                reason = UNCERTAIN if uncertain else "The reviewed form expired before submission."
                submission.fail(db, run, reason, uncertain=uncertain)
            else:
                db.rollback()
