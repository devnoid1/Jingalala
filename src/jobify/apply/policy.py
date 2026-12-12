"""Shared eligibility checks at queue time and immediately before an employer write."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from src.core.config import settings
from src.core.models import Application, Job, UserJob
from src.core.models.apply import ApplyConsent, ApplyDraft
from src.jobify.jobs.logos import company_key
from src.jobify.jobs.service import match_score, profile_for

from . import service
from .forms import portals


def deny(code, message):
    raise HTTPException(409, {"code": code, "message": message})


def check(db, user, draft, now: datetime):
    if not settings.apply_browser_enabled or not user.is_active:
        deny("APPLY_UNAVAILABLE", "Sending is disabled for this account.")
    for kind in (["auto_apply", "portal_accounts"] if draft.portal == "workday" else ["auto_apply"]):
        granted = db.query(ApplyConsent.granted_at).filter_by(
            user_id=user.id, kind=kind, version=service.CONSENT_VERSION, revoked_at=None
        ).scalar()
        if not granted or (draft.approved_at and granted > draft.approved_at):
            deny("CONSENT_REQUIRED", "Permission changed. Review your settings and approve again.")
    if not draft.approved_at or draft.approved_revision != draft.revision or not draft.expires_at or draft.expires_at <= now:
        deny("APPROVAL_EXPIRED", "Review and approve this application again.")
    job = db.get(Job, draft.job_id) if draft.job_id else None
    if job and (job.expired_at or portals.identity(job.url) != portals.identity(draft.url)):
        deny("JOB_CHANGED", "The posting expired or changed. Check the employer listing.")
    if job and db.query(UserJob.id).filter_by(user_id=user.id, job_id=job.id).filter(UserJob.applied_at.isnot(None)).first():
        deny("ALREADY_APPLIED", "This job is already marked applied.")
    prefs = service.get_settings(db, user)
    names = {company_key(name) for name in (draft.company, job.company if job else None,
                                             portals.employer_hint(draft.url))} - {""}
    if names.intersection(prefs.blocklist):
        deny("BLOCKED_COMPANY", "This employer is on your blocklist.")
    profile = profile_for(db, user) if job else None
    if (job and profile and match_score(job, profile) < prefs.min_match) or (
        prefs.mode != "review" and (not job or not profile)
    ):
        deny("MATCH_REQUIRED", "This job does not meet your minimum match. Check Apply settings.")
    _limits(db, user, draft, job, prefs, names, now)


def _limits(db, user, draft, job, prefs, names, now):
    local = now.replace(tzinfo=UTC).astimezone(ZoneInfo(prefs.timezone))
    start, end = prefs.quiet_start_hour, prefs.quiet_end_hour
    if start is not None and end is not None and (local.hour - start) % 24 < (end - start) % 24:
        deny("QUIET_HOURS", "Your quiet hours are active. Try again later.")
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC).replace(tzinfo=None)
    cutoff = now - timedelta(days=prefs.cooldown_days)
    count = 0
    others = db.query(ApplyDraft).filter(ApplyDraft.user_id == user.id, ApplyDraft.id != draft.id,
                                        ApplyDraft.status.in_(("submitting", "sending", "submitted", "unverified")))
    for other in others:
        if (job and other.job_id == job.id) or portals.identity(other.url) == portals.identity(draft.url):
            deny("ALREADY_APPLIED", "Check the existing attempt before applying again.")
        pending = other.status in ("submitting", "sending")
        when = other.submitted_at or other.attempted_at or other.updated_at
        count += int(pending or when >= midnight)
        if prefs.cooldown_days and (pending or when >= cutoff) and names.intersection(
            {company_key(other.company), company_key(portals.employer_hint(other.url))}
        ):
            deny("COOLDOWN", "Your employer cooldown is active.")
    if count >= prefs.daily_cap:
        deny("DAILY_CAP", "You reached your daily application limit, including pending applications.")
    if prefs.cooldown_days:
        recent = db.query(Application.company).filter(Application.user_id == user.id, Application.applied_at >= cutoff)
        if any(company_key(company) in names for (company,) in recent):
            deny("COOLDOWN", "Your employer cooldown is active.")
