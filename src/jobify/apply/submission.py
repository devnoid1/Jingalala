"""Validate employer form approvals and manage the one-attempt submission lifecycle."""

import json
import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import httpx
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from src.api.contract import iso_utc, scoped
from src.core.auth.supabase_auth import is_placeholder_email
from src.core.config import settings
from src.core.models import Application, Job, User, UserJob
from src.core.models.apply import ApplyRun
from src.jobify.jobs.logos import company_key
from src.jobify.resume import studio
from src.jobify.resume.tailoring.profile import claims_text
from src.services import credit_service, task_dispatch

from . import greenhouse, review, service, tasks
from .schemas import ReviewFields, SubmissionApproval

PREVIEW_TTL = timedelta(minutes=30)
SUBMIT_TIMEOUT = timedelta(minutes=5)
RUN_TASK = "src.tasks.submit_application"
EMAIL_FORMAT = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _owned(db: Session, user: User, job_id: int):
    return scoped(db.query(ApplyRun), ApplyRun, user).filter_by(job_id=job_id).one_or_none()


def status(db: Session, user: User, job_id: int) -> dict | None:
    run = _owned(db, user, job_id)
    if run is None:
        return None
    return _payload(run, user)


def _payload(run: ApplyRun, user: User) -> dict:
    return {
        "state": run.state,
        "revision": run.preview_revision,
        "draftRevision": run.draft_revision,
        "board": run.board,
        "postingId": run.posting_id,
        "reason": run.reason,
        "form": json.loads(run.form),
        "values": json.loads(run.values),
        "receipt": json.loads(run.receipt) if run.receipt else None,
        "creditCost": run.credits_charged if run.approved_at else credit_cost(user),
        "refunded": run.credits_refunded,
        "canSubmit": run.board in settings.apply_greenhouse_boards,
        "attempted": run.submit_attempted_at is not None,
        "expiresAt": iso_utc(run.expires_at),
    }


def _posting(job: Job, *, for_submission: bool = False) -> greenhouse.Posting:
    posting = greenhouse.posting_for(job.url)
    if posting is None:
        raise review._conflict("FORM_UNAVAILABLE", "Employer form previews are available for supported Greenhouse postings.")
    if for_submission and not greenhouse.enabled(posting):
        raise review._conflict("SUBMISSION_UNAVAILABLE", "This employer has not enabled direct submission.")
    return posting


def _draft(db: Session, user: User, job_id: int, revision: str):
    row, _ = review._current(db, user, job_id, revision)
    if row.reviewed_at is None:
        raise review._conflict("DRAFT_REVIEW_REQUIRED", "Approve the application draft before opening the employer form.")
    return row


def _initial_values(db: Session, user: User, draft, form: dict) -> dict:
    fields = ReviewFields.model_validate_json(draft.fields)
    names = (fields.name or "").rsplit(maxsplit=1)
    available = {field["name"] for field in form["fields"]}
    defaults = {"first_name": names[0] if names else "", "last_name": names[1] if len(names) > 1 else "",
                "email": fields.email or "", "phone": fields.phone or ""}
    if "resume_text" in available:
        profile, _ = studio.get_profile(db, user)
        text = claims_text(profile)
        if len(text) <= 40_000:
            defaults["resume_text"] = text
    return {name: value for name, value in defaults.items() if name in available and value}


def prepare(db: Session, user: User, job_id: int, revision: str) -> dict:
    existing = _owned(db, user, job_id)
    if existing and (existing.state == "queued" or existing.submit_attempted_at is not None):
        return _payload(existing, user)
    job = review._job(db, job_id)
    posting = _posting(job)
    _draft(db, user, job_id, revision)
    uid = user.id
    db.rollback()  # Release read connections while the employer responds.
    try:
        with httpx.Client(timeout=10) as client:
            form = greenhouse.read_form(client, posting)
    except greenhouse.FormUnavailableError as exc:
        raise HTTPException(502, str(exc)) from exc
    user = db.get(User, uid)
    if user is None:
        raise HTTPException(401, "Account is unavailable")
    service.lock_user(db, user)
    run = _owned(db, user, job_id)
    if run and (run.state == "queued" or run.submit_attempted_at is not None):
        return _payload(run, user)
    draft = _draft(db, user, job_id, revision)
    if _posting(review._job(db, job_id)) != posting:
        raise review._conflict("REVIEW_CHANGED", "The employer posting changed. Open its latest draft.")
    duplicate = scoped(db.query(ApplyRun.id), ApplyRun, user).filter(
        ApplyRun.job_id != job_id, ApplyRun.board == posting.board, ApplyRun.posting_id == str(posting.job_id),
    ).first()
    if duplicate:
        raise review._conflict("DUPLICATE_POSTING", "Open the employer form from the original listing.")
    defaults = _initial_values(db, user, draft, form)
    if run is None:
        run = ApplyRun(user_id=uid, job_id=job_id)
        db.add(run)
    run.board, run.posting_id = posting.board, str(posting.job_id)
    run.draft_revision, run.preview_revision = revision, str(uuid4())
    run.form, run.values = json.dumps(form), json.dumps(defaults)
    run.consent_at, run.state, run.reason = draft.consent_at, "preview", None
    run.credits_charged, run.credits_refunded = 0, False
    run.approved_at = None
    run.expires_at = min(draft.expires_at, datetime.utcnow() + PREVIEW_TTL)
    db.flush()
    tasks.sync_form(db, run, form["blocked"])
    db.commit()
    return _payload(run, user)


def _validated(form: dict, supplied: dict) -> dict:
    if form["blocked"]:
        raise review._conflict("FORM_REQUIRES_MANUAL", "Complete this employer form on the employer site.")
    if supplied.keys() - {field["name"] for field in form["fields"]}:
        raise HTTPException(422, "The submission contains fields outside the reviewed form.")
    values = {}
    for field in form["fields"]:
        name, kind = field["name"], field["type"]
        value = supplied.get(name)
        if value in (None, "", []):
            if field["required"]:
                raise HTTPException(422, f"Complete the required field: {field['label']}.")
            continue
        if kind in {"multiple", "select"}:
            allowed = {option["value"] for option in field["options"]}
            if kind == "multiple" and isinstance(value, list) and len(set(value)) == len(value) and set(value) <= allowed:
                values[name] = value
                continue
            if kind == "select" and isinstance(value, str) and value in allowed:
                values[name] = value
                continue
            raise HTTPException(422, f"Choose a listed option for {field['label']}.")
        if not isinstance(value, str) or not value.strip() or any(
            (ord(char) < 32 and (kind != "textarea" or char not in "\t\n")) or 0xD800 <= ord(char) <= 0xDFFF
            for char in value
        ):
            raise HTTPException(422, f"Enter valid text for {field['label']}.")
        if name in {"first_name", "last_name", "email", "phone"} and len(value) > 255:
            raise HTTPException(422, f"Enter a shorter value for {field['label']}.")
        if name == "email" and (not EMAIL_FORMAT.fullmatch(value) or is_placeholder_email(value)):
            raise HTTPException(422, "Enter a valid email address.")
        values[name] = value
    return values


def _check_limits(db: Session, user: User, job: Job, now: datetime, exclude_id: int) -> None:
    prefs = service.get_settings(db, user)
    local = now.replace(tzinfo=UTC).astimezone(ZoneInfo(prefs.timezone))
    start, end = prefs.quiet_start_hour, prefs.quiet_end_hour
    if start is not None and end is not None:
        quiet = start <= local.hour < end if start < end else local.hour >= start or local.hour < end
        if quiet:
            raise review._conflict("QUIET_HOURS", "Submissions are paused during your quiet hours.")
    day_start = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC).replace(tzinfo=None)
    cooldown_start = now - timedelta(days=prefs.cooldown_days)
    recent = min(day_start, cooldown_start)
    manual = scoped(db.query(Application.company, Application.applied_at), Application, user).filter(
        Application.applied_at >= recent, Application.source.is_distinct_from("auto_apply"),
    )
    activity_at = func.coalesce(ApplyRun.submit_attempted_at, ApplyRun.approved_at)
    automatic = scoped(db.query(Job.company, activity_at), ApplyRun, user).join(
        Job, Job.id == ApplyRun.job_id,
    ).filter(ApplyRun.id != exclude_id, activity_at >= recent,
             ApplyRun.state.in_(("queued", "sending", "applied", "unverified")))
    activity = manual.all() + automatic.all()
    if sum(at >= day_start for _, at in activity) >= prefs.daily_cap:
        raise review._conflict("DAILY_CAP", "You’ve reached your daily application limit.")
    if prefs.cooldown_days and any(at >= cooldown_start and company_key(company) == company_key(job.company)
                                   for company, at in activity):
        raise review._conflict("EMPLOYER_COOLDOWN", "Your application cooldown for this employer is still active.")


def confirm(db: Session, user: User, job_id: int, request: SubmissionApproval) -> dict:
    service.lock_user(db, user)
    run = _owned(db, user, job_id)
    if run is None:
        raise HTTPException(404, "Employer form preview not found")
    if run.preview_revision != request.revision:
        raise review._conflict("REVIEW_CHANGED", "Open the latest employer form and review it again.")
    if run.state in {"queued", "sending", "applied", "unverified"}:
        values = _validated(json.loads(run.form), request.values)
        if values != json.loads(run.values):
            raise review._conflict("SUBMISSION_CONFIRMED", "An application with different answers was already confirmed. Reload its status.")
    if run.state == "queued" and run.expires_at <= datetime.utcnow():
        fail(db, run, "The reviewed form expired before submission.")
        return _payload(run, user)
    if run.state == "preview":
        _authorize(db, user, run)
        _check_limits(db, user, review._job(db, job_id), datetime.utcnow(), run.id)
        run.values = json.dumps(_validated(json.loads(run.form), request.values))
        run.credits_charged = _charge(db, user, run, request.credit_cost)
        run.approved_at = datetime.utcnow()
        run.state = "queued"
    response, run_id = _payload(run, user), run.id
    db.commit()
    if response["state"] == "queued":
        response["dispatched"] = task_dispatch.send(RUN_TASK, args=[run_id], queue=settings.apply_queue)
    return response


def credit_cost(user: User) -> int:
    return 0 if user.is_superuser or user.subscription_tier == "unlimited" else credit_service.CREDIT_COSTS["auto_apply"]


def _charge(db: Session, user: User, run: ApplyRun, approved_cost: int) -> int:
    db.refresh(user)
    amount = credit_cost(user)
    if amount != approved_cost:
        raise review._conflict("SUBMISSION_COST_CHANGED", "Reload the form to review the current credit cost.")
    if amount:
        credit_service.deduct_credits(db, user.id, amount, "auto_apply", f"run:{run.id}", commit=False)
    return amount


def _authorize(db: Session, user: User, run: ApplyRun) -> greenhouse.Posting:
    if not user.is_active:
        raise HTTPException(401, "Account is unavailable")
    if run.expires_at <= datetime.utcnow():
        raise review._conflict("REVIEW_EXPIRED", "Review a fresh employer form before submitting.")
    _draft(db, user, run.job_id, run.draft_revision)
    if review._consent(db, user) != run.consent_at:
        raise review._conflict("CONSENT_REQUIRED", "Renew your consent and review a fresh employer form.")
    posting = _posting(review._job(db, run.job_id), for_submission=True)
    if (posting.board, str(posting.job_id)) != (run.board, run.posting_id):
        raise review._conflict("REVIEW_CHANGED", "The employer posting changed. Review the latest form.")
    return posting


def authorize_for_worker(db: Session, user: User, run: ApplyRun, *, lock_posting: bool = False) -> greenhouse.Posting:
    if lock_posting and db.query(Job.id).filter_by(id=run.job_id).with_for_update(read=True).scalar() is None:
        raise HTTPException(404, "Job not found")
    posting = _authorize(db, user, run)
    _check_limits(db, user, review._job(db, run.job_id), datetime.utcnow(), run.id)
    return posting


def error_message(exc: HTTPException) -> str:
    return exc.detail["message"] if isinstance(exc.detail, dict) else str(exc.detail)


def begin_attempt(db: Session, run: ApplyRun, current_form: dict) -> dict | None:
    if current_form != json.loads(run.form) or run.submit_attempted_at is not None:
        return None
    values = _validated(current_form, json.loads(run.values))
    # Commit the attempt marker before the only call that can submit to the employer.
    # Redelivery of the same task cannot cause another POST.
    run.submit_attempted_at = datetime.utcnow()
    run.state = "sending"
    db.commit()
    return values


def _refund(db: Session, run: ApplyRun) -> None:
    if run.credits_charged and not run.credits_refunded:
        credit_service.add_credits(db, run.user_id, run.credits_charged, "auto_apply_refund",
                                   f"run:{run.id}", commit=False)
        run.credits_refunded = True


def locked_run(db: Session, run_id: int) -> tuple[ApplyRun | None, User | None]:
    uid = db.query(ApplyRun.user_id).filter_by(id=run_id).scalar()
    user = db.get(User, uid) if uid is not None else None
    if user is None:
        return None, None
    try:
        service.lock_user(db, user)
    except HTTPException:
        db.rollback()
        return None, None
    db.refresh(user)
    row = scoped(db.query(ApplyRun), ApplyRun, user).filter_by(id=run_id).populate_existing().one_or_none()
    return row, user


def cancel_pending(db: Session, user: User) -> None:
    runs = scoped(db.query(ApplyRun), ApplyRun, user)
    for run in runs.filter_by(state="queued"):
        run.state = "failed"
        run.reason = "You withdrew permission before submission."
        _refund(db, run)
        db.flush()
    tasks.close_unsent(db, user)
    runs.filter_by(state="preview").delete()


def fail(db: Session, run: ApplyRun, reason: str, *, uncertain: bool = False, needs_review: bool = False) -> None:
    run.state = "unverified" if uncertain else "failed"
    run.reason = reason[:255]
    if uncertain:
        tasks.open_task(db, run, "check_receipt", [run.reason])
    elif needs_review:
        tasks.open_task(db, run, "review_form", [run.reason])
    _refund(db, run)
    db.commit()


def record_proof(db: Session, run: ApplyRun, user: User, posting: greenhouse.Posting, receipt: dict) -> None:
    now = datetime.utcnow()
    job = review._job(db, run.job_id)
    proof = {**receipt, "provider": "Greenhouse", "recordedAt": iso_utc(now),
             "postingId": posting.job_id, "board": posting.board}
    run.receipt = json.dumps(proof)
    application = Application(user_id=user.id, job_id=job.id, company=json.loads(run.form)["company"] or job.company,
                              position=json.loads(run.form)["title"], source="auto_apply", ats_detected="greenhouse", status="applied",
                              applied_at=now, kanban_stage="applied", email_subject="Submitted through Greenhouse",
                              proof_url=f"/app/apply-review/{job.id}", proof_notes=run.receipt)
    db.add(application)
    db.flush()
    run.application_id, run.state = application.id, "applied"
    flag = scoped(db.query(UserJob), UserJob, user).filter_by(job_id=job.id).one_or_none()
    if flag is None:
        flag = UserJob(user_id=user.id, job_id=job.id)
        db.add(flag)
    flag.applied_at = flag.applied_at or now
    db.commit()
