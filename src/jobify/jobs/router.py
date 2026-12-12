"""
jobify_router.py — Phase 1 of the Jobify MVP: current user, subscription, jobs.

Paths and shapes follow jobify/docs/INTEGRATION.md and jobify/src/services/
(authService.js, jobService.js). The frontend is the spec; Jobify calls these with
VITE_API_BASE_URL=https://<host>/api. Auth comes from the app-level
enforce_auth_unless_public dependency; handlers still take get_current_user so
they always have a real user row.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from src.api.contract import iso_utc, scoped
from src.api.deps import CURRENT_USER, DB_SESSION
from src.config import settings
from src.core.analytics import capture
from src.core.auth import welcome
from src.core.auth.supabase_auth import on_user_created
from src.core.models.network import fold_contact_search
from src.jobify.jobs import rank_cache
from src.jobify.jobs import service as jj
from src.jobify.jobs.sectors import SECTOR_TITLES, TECH_TITLE, normalize_sector
from src.jobify.network import service as network_service
from src.models import CandidateProfile, Job, User, UserJob

router = APIRouter(prefix="/api", tags=["Jobify"])


@on_user_created
def fetch_jobs_for_new_user(db: Session, user: User) -> None:
    """A new user's Jobs page shouldn't start empty: nudge the worker to fetch fresh jobs, once, at signup.
    Registered on the auth layer's user-created hook so src/core never imports feature code. request_fetch never
    raises, applies its own cooldowns, and is looked up at call time (tests patch it)."""
    from src.services import catalog_fetch

    catalog_fetch.request_fetch(db, user_id=user.id, reason="signup")

# Match % is computed in Python per user, so list filtering/sorting runs over at most
# this many SQL-prefiltered rows (newest first). Raise it, or precompute scores, once
# the catalog outgrows it.

# subscription_tier values (billing_service) -> Jobify plan ids (jobify/src/data/plans.js)
# Basic and Pro are the two sold plans; there is no free plan ("free" means no plan). Legacy tier names map to the nearest one.
PLAN_BY_TIER = {"basic": "basic", "starter": "basic", "pro": "pro", "unlimited": "pro"}
STATUS_BY_SUB = {"active": "active", "trialing": "active", "past_due": "past_due",
                 "canceled": "cancelled", "cancelled": "cancelled", "expired": "cancelled"}


# --- me ------------------------------------------------------------------------

@router.get("/me")
def get_me(user: User = CURRENT_USER) -> dict[str, Any]:
    return {
        "id": user.auth_user_id or user.clerk_user_id or str(user.id),
        "name": user.full_name or user.email,
        "email": user.email,
        "avatar": None,
        "source": "account",
    }


@router.get("/me/subscription")
def get_subscription(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    plan = PLAN_BY_TIER.get((user.subscription_tier or "").lower())
    raw = (user.subscription_status or "").lower()
    one_time = raw == "one_time"
    if one_time:
        # One month, no autopay (plan_catalog.PASS_DAYS): open until current_period_end, then closed. It never renews.
        until = user.current_period_end
        status = "active" if plan and until and until > datetime.now(UTC).replace(tzinfo=None) else ("cancelled" if plan else "none")
    else:
        status = STATUS_BY_SUB.get(raw, "none") if plan else "none"
    paid_access = bool(plan and status == "active")
    # Free start: a new account's welcome credits open the app until they are spent or the account pays (welcome.py).
    free_start = not paid_access and not user.is_superuser and welcome.has_free_start(db, user)
    return {
        "plan": plan,
        "interval": "once" if one_time else "monthly",  # no interval column for subscriptions yet
        "status": status,
        # There is no free plan: the app is open to an active plan, a free start (welcome credits left, never paid) and
        # admins. A payment that failed (past_due) pauses access until it succeeds, as the Terms say. The frontend sends
        # everyone else to /plans.
        "access": bool(user.is_superuser or paid_access or free_start),
        "freeStart": free_start,
        "creditsRemaining": user.credits_balance or 0,
        "renewsAt": None if one_time else iso_utc(user.current_period_end),
        "endsAt": iso_utc(user.current_period_end) if one_time else None,
    }


# --- matching profile ------------------------------------------------------------
# Feeds match % (src/jobify/jobs/service.match_score). Stored on CandidateProfile so the
# portfolio/resume features share one profile per user.

class MatchProfile(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=50)
    targetRoles: list[str] = Field(default_factory=list, max_length=20)
    yearsOfExperience: float | None = Field(default=None, ge=0, le=50)
    locations: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("skills", "targetRoles", "locations")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()  # case-insensitive dedupe in O(n)
        for raw in v:
            item = " ".join(str(raw).split())[:60]
            if item and item.lower() not in seen:
                seen.add(item.lower())
                out.append(item)
        return out


def _profile_out(profile: CandidateProfile | None) -> dict[str, Any]:
    if profile is None:
        data = MatchProfile()
    else:
        data = MatchProfile(skills=jj._json_list(profile.skills), targetRoles=jj._json_list(profile.target_roles),
                            yearsOfExperience=profile.years_of_experience,
                            locations=jj._json_list(profile.target_locations))
    out = data.model_dump()
    out["complete"] = bool(data.skills)  # skills carry 60% of match; the minimum for a useful score
    return out


@router.get("/me/profile")
def get_profile(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return _profile_out(jj.profile_for(db, user))


@router.put("/me/profile")
def put_profile(body: MatchProfile, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    profile = jj.profile_for(db, user)
    if profile is None:
        profile = CandidateProfile(user_identifier=user.clerk_user_id or f"user_{user.id}",
                                   full_name=user.full_name or user.email, email=user.email)
        db.add(profile)
    previous_roles = {r.lower() for r in jj._json_list(profile.target_roles)}
    profile.skills = json.dumps(body.skills)
    profile.target_roles = json.dumps(body.targetRoles)
    profile.years_of_experience = body.yearsOfExperience
    profile.target_locations = json.dumps(body.locations)
    db.commit()
    db.refresh(profile)
    added = [r for r in body.targetRoles if r.lower() not in previous_roles]
    if added:  # new target roles: ask the worker for fresh jobs for just those (cooldown + caps inside)
        from src.services import catalog_fetch

        catalog_fetch.request_fetch(db, user_id=user.id, roles=added, reason="roles")
    result = _profile_out(profile)
    capture(
        "matching_profile_saved",
        {
            "profile_complete": result["complete"],
            "skills_count": len(body.skills),
            "target_roles_count": len(body.targetRoles),
            "locations_count": len(body.locations),
        },
    )
    return result


# --- jobs ----------------------------------------------------------------------

@router.get("/jobs")
def list_jobs(
    user: User = CURRENT_USER,
    db: Session = DB_SESSION,
    q: str = "",
    workModes: list[str] = Query(default=[]),
    types: list[str] = Query(default=[]),
    countries: list[str] = Query(default=[]),
    skills: list[str] = Query(default=[]),
    matchOnly: bool = False,
    minSalaryUsd: float = Query(default=0, ge=0),
    maxYears: int | None = Query(default=None, ge=0, le=50),
    sort: str = Query(default="match", pattern="^(match|recent|salary|title|network)$"),
    sector: str = "",
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    query = db.query(Job).filter(Job.expired_at.is_(None))
    needle = q.strip().lower()
    if needle:
        term = f"%{needle}%"
        query = query.filter(or_(
            func.lower(Job.title).like(term), func.lower(Job.company).like(term),
            func.lower(Job.location).like(term), func.lower(Job.tags).like(term),
        ))
    sector = normalize_sector(sector)
    if sector:
        title = func.lower(Job.title)
        tech = title.regexp_match(TECH_TITLE.pattern)
        if sector == "tech":
            query = query.filter(tech)
        elif sector in SECTOR_TITLES:
            query = query.filter(title.regexp_match(SECTOR_TITLES[sector].pattern), ~tech)
        else:
            raise HTTPException(422, "Unknown job sector")
    for skill in skills:  # cheap SQL prefilter; exact match re-checked in filter_and_sort
        query = query.filter(func.lower(Job.tags).like(f"%{skill.strip().lower()}%"))

    by_network = sort == "network"
    if by_network and not settings.network_enabled:
        raise HTTPException(422, "Sorting by people you know isn't available")
    profile = jj.profile_for(db, user)
    mp = jj.MatchProfile.of(profile)
    filters = {"work_modes": workModes, "types": types, "countries": countries, "skills": skills, "match_only": matchOnly,
               "min_salary_usd": minSalaryUsd, "max_years": maxYears, "sort": "match" if by_network else sort,
               "sector": sector}

    # A user's ranked ids are computed once and cached (rank_cache.py): every later page, and every revisit, is one small
    # query for the rows shown. On a miss the scan reads small columns only: no descriptions, no provider blobs.
    # "People you know" (Network, opt-in): the match ranking, then a stable re-sort that puts employers where the user has
    # more saved contacts first. The match % itself is unchanged. The key carries the directory version, so it expires
    # when contacts or aliases change.
    extra = {"network": network_service.directory_version(db, user)} if by_network else {}
    sector_rules = {"sector_rules": 1} if sector else {}
    key = rank_cache.make_key(user.id, mp.fingerprint() if mp else None, {**filters, "q": needle, "by": sort, **extra, **sector_rules})
    ranked = rank_cache.get(key)
    if ranked is None:
        rows = query.options(jj.light_columns()).order_by(Job.fetched_at.desc()).limit(settings.jobs_scan_rows).all()
        ranked = jj.rank(rows, mp, **filters)
        if by_network:
            company = {row.id: row.company for row in rows}
            counts = network_service.employer_counts(db, user, set(company.values()))
            known = {job_id: counts.get(fold_contact_search(name), 0) for job_id, name in company.items()}
            ranked = sorted(ranked, key=lambda item: -known.get(item[0], 0))
        rank_cache.put(key, ranked)
    return jj.page_of(db, ranked, mp, page=page, page_size=pageSize)


@router.get("/jobs/{job_id:int}")
def get_job(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(404, "Job not found")
    return jj.to_ui_job(job, jj.profile_for(db, user), logos=jj.logos_for(db, [job.company]))


# --- per-user job state ----------------------------------------------------------

def _state(db: Session, user: User) -> dict[str, list[str]]:
    rows = scoped(db.query(UserJob), UserJob, user).all()
    return {
        "saved": [str(r.job_id) for r in rows if r.saved_at],
        "applied": [str(r.job_id) for r in rows if r.applied_at],
    }


def _user_job(db: Session, user: User, job_id: int) -> UserJob:
    if not db.query(Job.id).filter(Job.id == job_id).first():
        raise HTTPException(404, "Job not found")
    row = scoped(db.query(UserJob), UserJob, user).filter(UserJob.job_id == job_id).first()
    if row is None:
        row = UserJob(user_id=user.id, job_id=job_id)
        db.add(row)
    return row


@router.get("/me/jobs/state")
def get_job_state(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, list[str]]:
    return _state(db, user)


@router.put("/me/jobs/{job_id:int}/saved")
def set_saved(
    job_id: int,
    user: User = CURRENT_USER,
    db: Session = DB_SESSION,
    body: dict[str, Any] | None = Body(default=None),
) -> dict[str, list[str]]:
    """Body {"saved": bool} sets the flag; no body toggles (jobService.toggleSaved)."""
    row = _user_job(db, user, job_id)
    saved = (row.saved_at is None) if not body or "saved" not in body else bool(body["saved"])
    row.saved_at = datetime.utcnow() if saved else None
    db.commit()
    if saved:
        capture("job_saved")
    return _state(db, user)


@router.post("/me/jobs/{job_id:int}/applied")
def mark_applied(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, list[str]]:
    """Records that the user applied. Never submits anything to the employer.

    Only flags the job: JobsPage.apply() creates the Applications card itself via
    POST /applications, so creating one here too would duplicate it.
    """
    row = _user_job(db, user, job_id)
    was_already_applied = row.applied_at is not None
    if not was_already_applied:
        row.applied_at = datetime.utcnow()
    db.commit()
    if not was_already_applied:
        capture("job_application_marked")
    return _state(db, user)
