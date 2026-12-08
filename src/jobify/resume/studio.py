"""Resume studio: the structured profile, and paid AI runs (import / tailor / refine) that write from it.

Billing is the same shape as the contact lookup: one ResumeTask row per run, credits charged up front, refunded
once (credits_refunded) when the run fails, times out, produces nothing, or the request is declined. The AI work
runs on the Celery worker (the API only queues it). Facts come only from the user's ResumeProfile; see
src/jobify/resume/tailoring/.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.config import settings
from src.core.ai_observability import reset_generation_context, set_generation_context
from src.jobify.jobs import service as jobs_service
from src.jobify.onboarding import service as onboarding
from src.jobify.resume import capacity
from src.jobify.resume import insights as resume_insights
from src.jobify.resume import sync as resume_sync
from src.jobify.resume.tailoring import (
    ats,
    ats_review,
    auto,
    intake,
    pipeline,
    posting_cache,
    resume_parse,
    revise,
)
from src.jobify.resume.tailoring import llm as llm_mod
from src.jobify.resume.tailoring.grounding import Grounding
from src.jobify.resume.tailoring.profile import Basics, Experience, Profile, Project, Skill
from src.jobify.textclean import clean_data
from src.models import Job, ResumeProfile, ResumeReview, ResumeTask, TailoredResume, User
from src.services import task_dispatch
from src.services.credit_service import CREDIT_COSTS, add_credits, deduct_credits

log = logging.getLogger(__name__)

PROFILE_MAX_BYTES = 150_000
MAX_ITEMS = {"skills": 200, "experience": 40, "projects": 40, "education": 20, "certifications": 40, "languages": 20, "highlights": 40}
MAX_BULLETS = 15
MAX_BULLET_CHARS = 500
MAX_ACTIVE_PER_USER = 2
# A run the worker never finished (killed at its 150 s hard limit, or a lost worker) is failed and refunded after this.
# It must stay above resume_run_deadline_s + the worker's time limit, and below the frontend's polling window (~4 min).
STALE_AFTER = timedelta(minutes=3)
HISTORY_LIMIT = 10
ACTIVE = ("queued", "running")
COST_KEY = {"import": "resume_import", "tailor": "resume_tailor", "refine": "resume_refine", "review": "resume_review",
            "interview": "interview_prep"}   # interview: src/jobify/interview/service.run_prep
POINTER_STATUSES = ("open", "applied", "dismissed")
AI_TEXT_CHARS = 50_000                     # resume text kept in an import task's payload while the AI pass runs


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def costs() -> dict[str, int]:
    """What the resume page's runs cost (the interview prep run shares this queue but has its own costs: interview/service)."""
    return {kind: CREDIT_COSTS[key] for kind, key in COST_KEY.items() if kind != "interview"}


# ── the profile ──────────────────────────────────────────────────────────────────────────────────────────

def _json_list(raw: str | None) -> list[Any]:
    try:
        val = json.loads(raw or "[]")
    except ValueError:
        return []
    return val if isinstance(val, list) else []


def bootstrap_profile(db: Session, user: User) -> Profile:
    """A starting point from what Jobify already knows about the user (the matching profile, experiences,
    projects). Nothing is invented: fields stay empty when unknown."""
    cp = jobs_service.profile_for(db, user)
    if cp is None:
        return Profile()
    skills = [Skill(id=f"s{i}", name=str(n).strip()) for i, n in enumerate(_json_list(cp.skills), start=1) if str(n).strip()]
    ids = {s.name.casefold(): s.id for s in skills}
    experience = []
    for i, e in enumerate(sorted(cp.experiences or [], key=lambda x: x.display_order or 0) if hasattr(cp, "experiences") else [], start=1):
        techs = [str(t).strip() for t in _json_list(e.technologies)]
        experience.append(Experience(
            id=f"e{i}", role=e.title or "", company=e.company or "", location=e.location or "", start=e.start_date or "",
            end="" if e.is_current else (e.end_date or ""), current=bool(e.is_current),
            bullets=[str(a).strip() for a in _json_list(e.achievements) if str(a).strip()],
            skill_ids=[ids[t.casefold()] for t in techs if t.casefold() in ids]))
    projects = []
    for i, p in enumerate(getattr(cp, "projects", None) or [], start=1):
        techs = [str(t).strip() for t in _json_list(p.tech_stack)]
        projects.append(Project(
            id=f"p{i}", name=p.title or "", link=p.demo_url or p.github_repo_url or "",
            bullets=[b for b in (p.tagline, p.description) if b], skill_ids=[ids[t.casefold()] for t in techs if t.casefold() in ids]))
    return Profile(
        basics=Basics(name=cp.full_name or "", headline=cp.headline or cp.current_title or "", email=cp.email or "",
                      phone=cp.phone or "", city=cp.location or "", linkedin=cp.linkedin_url or "", summary=cp.bio_summary or ""),
        skills=skills, experience=experience, projects=projects)


def get_profile(db: Session, user: User) -> tuple[Profile, str]:
    """(profile, source): "saved" once the user has stored one, else "bootstrap" from Jobify's matching profile."""
    row = db.query(ResumeProfile).filter_by(user_id=user.id).first()
    if row is not None:
        try:
            return Profile.model_validate_json(row.data or "{}"), "saved"
        except ValidationError:
            log.warning("resume profile %s no longer validates; falling back to bootstrap", row.id)
    return bootstrap_profile(db, user), "bootstrap"


def _fix_ids(profile: Profile) -> Profile:
    """Every item needs a unique, non-empty id: model answers point at roles/projects/degrees by id."""
    for group, prefix in (("skills", "s"), ("experience", "e"), ("projects", "p"), ("education", "d"), ("certifications", "c")):
        seen: set[str] = set()
        for item in getattr(profile, group):
            if not item.id or item.id in seen:
                item.id = f"{prefix}{uuid.uuid4().hex[:8]}"
            seen.add(item.id)
    return profile


def save_profile(db: Session, user: User, data: dict[str, Any]) -> Profile:
    try:
        profile = Profile.model_validate(clean_data(data))
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="The profile isn't valid: " + str(exc.errors()[0].get("msg", "check the fields"))) from exc
    for group, cap in MAX_ITEMS.items():
        if len(getattr(profile, group)) > cap:
            raise HTTPException(status_code=422, detail=f"Too many {group} (at most {cap}).")
    for item in (*profile.experience, *profile.projects):
        if len(item.bullets) > MAX_BULLETS:
            raise HTTPException(status_code=422, detail=f"At most {MAX_BULLETS} bullets per role or project.")
        item.bullets = [b.strip()[:MAX_BULLET_CHARS] for b in item.bullets if b.strip()]
    _fix_ids(profile)
    raw = profile.model_dump_json()
    if len(raw.encode()) > PROFILE_MAX_BYTES:
        raise HTTPException(status_code=413, detail="The profile is too large.")
    row = db.query(ResumeProfile).filter_by(user_id=user.id).first()
    if row is None:
        db.add(ResumeProfile(user_id=user.id, data=raw))
    else:
        row.data = raw
    db.commit()
    return profile


def profile_out(profile: Profile, source: str) -> dict[str, Any]:
    return {"profile": profile.model_dump(), "source": source, "usable": profile.usable(), "costs": costs(),
            "insights": resume_insights.insights(profile)}


# ── paid tasks ───────────────────────────────────────────────────────────────────────────────────────────

def task_out(t: ResumeTask, db: Session | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"id": t.id, "kind": t.kind, "jobId": t.job_id, "status": t.status,
                           "creditsCharged": t.credits_charged, "refunded": bool(t.credits_refunded)}
    if db is not None and t.status == "queued":
        out["queue"] = capacity.queue_info(db, t)             # {position, etaSeconds}: lets the UI say "you're 3rd in line"
    if t.reply:
        out["reply"] = t.reply
    if t.status == "failed":
        out["error"] = t.error or "The run didn't complete."
    return out


def _refund(db: Session, t: ResumeTask, why: str) -> None:
    """Give the credits back once; the flag is set in the same transaction as the credit."""
    if t.credits_charged > 0 and not t.credits_refunded:
        t.credits_refunded = True
        add_credits(db, t.user_id, t.credits_charged, action=f"resume_{t.kind}_refund", reference_id=str(t.id), notes=why[:200])
    db.commit()


def _reap_if_stale(db: Session, t: ResumeTask | None) -> None:
    if t and t.status in ACTIVE and _now() - (t.started_at or t.created_at) > STALE_AFTER:
        t.status, t.error, t.finished_at, t.payload = "failed", "The run timed out. Your credits were refunded.", _now(), None
        _refund(db, t, "timed out")


def get_task(db: Session, user: User, task_id: int) -> dict[str, Any]:
    t = db.query(ResumeTask).filter_by(id=task_id, user_id=user.id).first()
    if t is None:
        raise HTTPException(status_code=404, detail="Task not found")
    _reap_if_stale(db, t)
    return task_out(t, db)


def require_model() -> None:
    """Fail before charging when no real AI model is configured on the server."""
    if not llm_mod.llm_configured():
        raise HTTPException(status_code=503, detail="AI resume writing isn't available yet. You weren't charged.")


def start_task(db: Session, user: User, kind: str, *, job_id: int | None = None, payload: dict | None = None) -> ResumeTask:
    """Charge, record and queue one run. 402 when short on credits, 429 when too many runs are active."""
    for t in db.query(ResumeTask).filter(ResumeTask.user_id == user.id, ResumeTask.status.in_(ACTIVE)).all():
        _reap_if_stale(db, t)
    active = db.query(ResumeTask).filter(ResumeTask.user_id == user.id, ResumeTask.status.in_(ACTIVE)).all()
    same = next((t for t in active if t.kind == kind and t.job_id == job_id), None)
    if same is not None:
        return same                                                       # idempotent: already paid for and running
    if len(active) >= MAX_ACTIVE_PER_USER:
        raise HTTPException(status_code=429, detail="You have resume runs still in progress. Wait for them to finish.")
    with capacity.admission(db):                                          # 503 BUSY before any charge; lock held until the run is committed
        cost = CREDIT_COSTS[COST_KEY[kind]]
        if kind == "import" and onboarding.free_import_available(db, user):
            cost = 0                                                      # welcome gift: the first successful read is free
        task = ResumeTask(user_id=user.id, kind=kind, job_id=job_id, status="queued", payload=json.dumps(payload) if payload else None)
        db.add(task)
        try:
            db.flush()
            deduct_credits(db, user.id, cost, action=COST_KEY[kind], reference_id=str(job_id or task.id))   # 402 when short
            task.credits_charged = cost
            db.commit()
        except HTTPException:
            db.rollback()
            raise
    if not task_dispatch.send("src.tasks.run_resume_task", args=[task.id], queue=settings.resume_queue):
        task.status, task.error, task.finished_at, task.payload = "failed", "We couldn't start this. Your credits were refunded.", _now(), None
        _refund(db, task, "could not queue")
        raise HTTPException(status_code=503, detail="Resume writing is unavailable right now. Your credits were refunded.")
    db.refresh(task)
    return task


def posting_text(job: Job) -> str:
    head = [job.title or "", job.company or "", job.location or ""]
    return "\n".join([*(h for h in head if h), "", jobs_service.clean_description(job.description)])


async def run_task(db: Session, task_id: int, *, llm: llm_mod.JsonLLM | None = None) -> dict[str, Any]:
    """Worker side. Never raises: any failure ends as 'failed' with the credits refunded."""
    t = db.get(ResumeTask, task_id)
    if t is None or t.status in ("done", "failed"):
        return {"status": "missing" if t is None else t.status}
    user = db.get(User, t.user_id)
    context_token = set_generation_context(
        distinct_id=(user.auth_user_id or user.clerk_user_id or str(user.id)) if user else None,
        session_id=f"resume-{t.id}",
        analytics_enabled=bool(user and user.analytics_enabled),
    )
    t.status, t.started_at = "running", _now()
    db.commit()
    try:
        label = ""
        if llm is None:
            llm, label = llm_mod.review_llm() if t.kind == "review" else (llm_mod.ChatChainLLM(), "chain")
        if t.kind == "review":
            work = _run_review(db, t, llm, label)
        else:
            from src.jobify.interview.service import run_prep

            runner = {"import": _run_import, "tailor": _run_tailor, "refine": _run_refine, "interview": run_prep}[t.kind]
            work = runner(db, t, llm)
        produced = await asyncio.wait_for(work, timeout=settings.resume_run_deadline_s)
        t.status, t.finished_at, t.payload = "done", _now(), None
        if not produced and t.credits_charged == 0:
            t.status = "failed"                                            # a free read that found nothing doesn't use up the gift
            t.error = (t.reply or "We couldn't read facts from that. Nothing was charged, so you can try again.")[:300]
            db.commit()
            return {"status": "failed", "refunded": False}
        if not produced:
            _refund(db, t, "nothing produced")
        else:
            db.commit()
        _log_run(t)
        return {"status": "done", "refunded": bool(t.credits_refunded)}
    except TimeoutError as exc:
        return _fail(db, task_id, "The AI model was too slow this time, so we stopped. Your credits were refunded; please try again.", exc)
    except (llm_mod.LLMUnavailableError, llm_mod.LLMBadOutputError) as exc:
        return _fail(db, task_id, "The AI model couldn't finish this. Your credits were refunded.", exc)
    except Exception as exc:
        return _fail(db, task_id, "The run didn't complete. Your credits were refunded.", exc)
    finally:
        reset_generation_context(context_token)


def _fail(db: Session, task_id: int, message: str, exc: BaseException) -> dict[str, Any]:
    log.error("resume task %s failed: %s", task_id, exc, exc_info=True)
    db.rollback()
    t = db.get(ResumeTask, task_id)
    t.status, t.error, t.finished_at, t.payload = "failed", message, _now(), None
    _refund(db, t, f"failed: {type(exc).__name__}")
    _log_run(t)
    return {"status": "failed", "refunded": True}


def _log_run(t: ResumeTask) -> None:
    """One line per finished run: how long it waited in the queue and how long it took (the numbers capacity.py needs)."""
    started, finished = t.started_at or t.created_at, t.finished_at or _now()
    log.info("resume_run kind=%s status=%s wait_s=%.1f run_s=%.1f refunded=%s", t.kind, t.status,
             max(0.0, (started - t.created_at).total_seconds()) if t.created_at else 0.0,
             max(0.0, (finished - started).total_seconds()), bool(t.credits_refunded))


def _digest(data: str | None) -> str:
    return hashlib.sha256((data or "").encode()).hexdigest()[:24]


def _http_message(detail: Any) -> str:
    if isinstance(detail, str):
        return detail
    if isinstance(detail, dict):
        error = detail.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            return error["message"]
        if isinstance(detail.get("message"), str):
            return detail["message"]
    return "The AI check could not be queued. Your quick read was saved."


def _summary(profile: Profile) -> str:
    bullets = sum(len(e.bullets) for e in (*profile.experience, *profile.projects))
    return (f"Read {len(profile.experience)} roles ({bullets} bullet points), {len(profile.projects)} projects, "
            f"{len(profile.education)} education entries and {len(profile.skills)} skills.")


def _capped(profile: Profile) -> Profile:
    """An imported profile within the limits a manual save enforces (save_profile)."""
    for group, cap in MAX_ITEMS.items():
        setattr(profile, group, getattr(profile, group)[:cap])
    for item in (*profile.experience, *profile.projects):
        item.bullets = [b.strip()[:MAX_BULLET_CHARS] for b in item.bullets if b.strip()][:MAX_BULLETS]
    return _fix_ids(profile)


def store_import(db: Session, user_id: int, profile: Profile) -> Profile:
    """Save an imported profile, keeping highlights the user entered manually."""
    profile = Profile.model_validate(clean_data(profile.model_dump()))      # no control characters are stored
    row = db.query(ResumeProfile).filter_by(user_id=user_id).first()
    if row is not None and not profile.highlights:
        try:
            profile.highlights = Profile.model_validate_json(row.data or "{}").highlights
        except ValidationError:
            log.warning("could not preserve highlights from invalid resume profile for user %s", user_id)
    profile = _capped(profile)
    if row is None:
        row = ResumeProfile(user_id=user_id, data="{}")
        db.add(row)
    row.data = profile.model_dump_json()
    db.commit()
    return profile


async def _run_import(db: Session, t: ResumeTask, llm: llm_mod.JsonLLM) -> bool:
    """The AI pass over an upload whose instant reading is already saved. It only replaces that reading when the
    model actually answered, and never over edits the user made in the meantime."""
    payload = json.loads(t.payload or "{}")
    text, base = payload.get("text", ""), payload.get("base")
    reading = await intake.read_resume(llm, text)
    profile = reading.profile
    if not reading.ai_used:
        t.reply = "The AI double-check didn't finish, so your resume was read without it. Check the details below."
        return False                                                       # refunded; the instant reading stands
    if not (profile.basics.name or profile.experience or profile.projects):
        t.reply = "The AI couldn't find anything more in that file than the quick read did."
        return False
    row = db.query(ResumeProfile).filter_by(user_id=t.user_id).first()
    if base and row is not None and _digest(row.data) != base:
        t.reply = "You edited your profile while the AI was reading, so your edits were kept and nothing was replaced."
        return False
    store_import(db, t.user_id, profile)
    user = db.get(User, t.user_id)
    if user is not None:
        from src.jobify.resume.file_import import parse_resume

        stated_years = parse_resume(text)["yearsOfExperience"]
        resume_sync.sync_matching(db, user, profile, stated_years=stated_years)
    t.reply = (_summary(profile) + " " + " ".join(reading.warnings)).strip()[:600]
    return True


def _user_profile(db: Session, user_id: int) -> Profile:
    user = db.get(User, user_id)
    profile, _ = get_profile(db, user)
    return profile


async def _run_tailor(db: Session, t: ResumeTask, llm: llm_mod.JsonLLM) -> bool:
    job = db.get(Job, t.job_id)
    profile = _user_profile(db, t.user_id)
    if job is None or not profile.usable():
        return False
    posting = posting_text(job)
    extracted = await posting_cache.read(llm, posting)
    match = await pipeline.match_requirements(llm, extracted, profile, posting)
    units = await pipeline.write_resume(llm, profile, extracted, match, posting)
    row = db.query(TailoredResume).filter_by(user_id=t.user_id, job_id=t.job_id).first()
    history = _push_history(row, "regenerated") if row else []
    fields = {"extracted": extracted.model_dump_json(), "match": json.dumps(match), "units": json.dumps(units),
              "history": json.dumps(history), "last_reply": None}
    if row is None:
        db.add(TailoredResume(user_id=t.user_id, job_id=t.job_id, **fields))
    else:
        for k, v in fields.items():
            setattr(row, k, v)
    return True


async def _run_refine(db: Session, t: ResumeTask, llm: llm_mod.JsonLLM) -> bool:
    row = db.query(TailoredResume).filter_by(user_id=t.user_id, job_id=t.job_id).first()
    job = db.get(Job, t.job_id)
    if row is None or job is None:
        return False
    request = (json.loads(t.payload or "{}")).get("request", "")
    units, reply, changed = await revise.revise(
        llm, _user_profile(db, t.user_id), pipeline.Extracted.model_validate_json(row.extracted), json.loads(row.units), request)
    t.reply = reply[:600] or None
    row.last_reply = t.reply
    if not changed:
        return False                                                       # declined or nothing to change: refunded
    row.history = json.dumps(_push_history(row, "refined"))
    row.units = json.dumps(units)
    return True


async def _run_review(db: Session, t: ResumeTask, llm: llm_mod.JsonLLM, label: str = "") -> bool:
    """The review is saved even when no rewrite passed the checks (its rule-based pointers are still useful), but the
    credits only stay charged when at least one line was rewritten."""
    job = db.get(Job, t.job_id)
    profile = _user_profile(db, t.user_id)
    if job is None or not profile.usable():
        return False
    result = await ats_review.review(llm, profile, job.title or "", job.company, posting_text(job), model_label=label)
    row = db.query(ResumeReview).filter_by(user_id=t.user_id, job_id=t.job_id).first()
    if row is None:
        db.add(ResumeReview(user_id=t.user_id, job_id=t.job_id, result=json.dumps(result)))
    else:
        row.result = json.dumps(result)
    n = result["stats"]["rewritten"]
    t.reply = (f"Checked {result['stats']['linesChecked']} lines and rewrote {n}." if n
               else "Your lines already read well for this job, or none could be improved without adding facts. "
                    "Your credits were refunded; the pointers below are free.")
    return n > 0


# ── the resume review (ATS pointers) ─────────────────────────────────────────────────────────────────────

def require_review_model() -> None:
    if not llm_mod.review_llm_configured():
        raise HTTPException(status_code=503, detail="Resume pointers aren't available yet. You weren't charged.")


def ats_preview(db: Session, user: User, job_id: int) -> dict[str, Any]:
    """The free, instant ATS check (no model, no credits): score, keywords and the top rule-based pointers."""
    job = _job_or_404(db, job_id)
    profile, source = get_profile(db, user)
    out: dict[str, Any] = {"jobId": job_id, "usable": profile.usable(), "source": source, "costs": costs()}
    if profile.usable():
        out.update(ats.preview(profile, job.title or "", posting_text(job)))
    return out


def review_out(row: ResumeReview) -> dict[str, Any]:
    return {**json.loads(row.result or "{}"), "updatedAt": row.updated_at.isoformat() if row.updated_at else None}


def review_state(db: Session, user: User, job_id: int) -> dict[str, Any]:
    row = db.query(ResumeReview).filter_by(user_id=user.id, job_id=job_id).first()
    latest = (db.query(ResumeTask).filter(ResumeTask.user_id == user.id, ResumeTask.job_id == job_id,
                                          ResumeTask.kind == "review").order_by(ResumeTask.id.desc()).first())
    _reap_if_stale(db, latest)
    out: dict[str, Any] = {"jobId": job_id, "costs": costs(), "task": task_out(latest, db) if latest else None}
    if latest and latest.status in ACTIVE:
        out["status"] = latest.status
    elif row is not None:
        out["status"] = "done"
    else:
        out["status"] = "failed" if latest and latest.status == "failed" else "none"
    if row is not None:
        out["review"] = review_out(row)
    return out


def start_review(db: Session, user: User, job_id: int, *, regenerate: bool = False) -> dict[str, Any]:
    _job_or_404(db, job_id)
    if not regenerate and db.query(ResumeReview).filter_by(user_id=user.id, job_id=job_id).first() is not None:
        return review_state(db, user, job_id)                              # already reviewed
    profile, _ = get_profile(db, user)
    if not profile.usable():
        raise HTTPException(status_code=422, detail="Upload your resume (or add your name and at least one role with bullets) first.")
    require_review_model()
    start_task(db, user, "review", job_id=job_id)
    return review_state(db, user, job_id)


def mark_pointer(db: Session, user: User, job_id: int, pointer_id: str, status: str) -> dict[str, Any]:
    """The user's verdict on one pointer (copied it in / dismissed it). Free; this is how suggestion quality is measured."""
    if status not in POINTER_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {', '.join(POINTER_STATUSES)}")
    row = db.query(ResumeReview).filter_by(user_id=user.id, job_id=job_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="No review for this job yet.")
    data = json.loads(row.result or "{}")
    target = next((p for p in data.get("pointers", []) if p.get("id") == pointer_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="That pointer doesn't exist.")
    target["status"] = status
    row.result = json.dumps(data)
    db.commit()
    return review_out(row)


# ── the tailored resume ──────────────────────────────────────────────────────────────────────────────────

def _push_history(row: TailoredResume, why: str) -> list[dict]:
    history = json.loads(row.history or "[]")
    history.append({"units": json.loads(row.units or "[]"), "why": why, "at": _now().isoformat()})
    return history[-HISTORY_LIMIT:]


def resume_out(row: TailoredResume) -> dict[str, Any]:
    match = json.loads(row.match) if row.match else None
    report = match.get("report") if isinstance(match, dict) else None
    return {"extracted": json.loads(row.extracted), "match": match, "report": report, "engine": "auto" if report else "ai",
            "units": json.loads(row.units), "canUndo": bool(json.loads(row.history or "[]")),
            "lastReply": row.last_reply, "updatedAt": row.updated_at.isoformat() if row.updated_at else None}


def auto_tailor(db: Session, user: User, job_id: int) -> dict[str, Any]:
    """The one-click resume for one job (tailoring/auto.py): built by rules from the user's own profile, so it is free,
    instant and needs no model or worker. Saved as this job's resume version; an earlier one stays in undo."""
    job = _job_or_404(db, job_id)
    profile, _ = get_profile(db, user)
    if not profile.usable():
        raise HTTPException(status_code=422, detail="Upload your resume (or add your name and at least one role with bullets) first.")
    units, report, extracted = auto.tailor(profile, job.title or "", job.company, posting_text(job))
    row = db.query(TailoredResume).filter_by(user_id=user.id, job_id=job_id).first()
    fields = {"extracted": extracted.model_dump_json(),
              "match": json.dumps({"items": [], "emphasise": [], "gaps": report["missing"], "report": report}),
              "units": json.dumps(units), "last_reply": None,
              "history": json.dumps(_push_history(row, "tailored") if row else [])}
    if row is None:
        db.add(TailoredResume(user_id=user.id, job_id=job_id, **fields))
    else:
        for k, v in fields.items():
            setattr(row, k, v)
    db.commit()
    return get_state(db, user, job_id)


VERSIONS_LIMIT = 50


def versions(db: Session, user: User) -> dict[str, Any]:
    """Every resume version the user has (one per job), newest first: for the version dropdown."""
    rows = (db.query(TailoredResume, Job.title, Job.company).join(Job, Job.id == TailoredResume.job_id)
            .filter(TailoredResume.user_id == user.id).order_by(TailoredResume.updated_at.desc()).limit(VERSIONS_LIMIT).all())
    items = []
    for row, title, company in rows:
        try:
            match = json.loads(row.match) if row.match else None
        except ValueError:
            match = None
        items.append({"jobId": row.job_id, "title": title or "", "company": company or "",
                      "engine": "auto" if isinstance(match, dict) and match.get("report") else "ai",
                      "updatedAt": row.updated_at.isoformat() if row.updated_at else None})
    return {"items": items}


def get_state(db: Session, user: User, job_id: int) -> dict[str, Any]:
    """Where this job's resume stands: none / queued / running / done / failed, plus the resume once it exists."""
    row = db.query(TailoredResume).filter_by(user_id=user.id, job_id=job_id).first()
    latest = (db.query(ResumeTask).filter(ResumeTask.user_id == user.id, ResumeTask.job_id == job_id,
                                          ResumeTask.kind.in_(("tailor", "refine"))).order_by(ResumeTask.id.desc()).first())
    _reap_if_stale(db, latest)
    out: dict[str, Any] = {"jobId": job_id, "costs": costs(), "task": task_out(latest, db) if latest else None}
    if latest and latest.status in ACTIVE:
        out["status"] = latest.status
    elif row is not None:
        out["status"] = "done"
    else:
        out["status"] = "failed" if latest and latest.status == "failed" else "none"
    if row is not None:
        out["resume"] = resume_out(row)
    return out


def _job_or_404(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def start_tailor(db: Session, user: User, job_id: int, *, regenerate: bool = False) -> dict[str, Any]:
    _job_or_404(db, job_id)
    existing = db.query(TailoredResume).filter_by(user_id=user.id, job_id=job_id).first()
    if existing is not None and not regenerate:
        return get_state(db, user, job_id)                                 # already written and paid for
    profile, _ = get_profile(db, user)
    if not profile.usable():
        raise HTTPException(status_code=422, detail="Add your name and at least one role or project with bullets to your resume profile first.")
    require_model()
    start_task(db, user, "tailor", job_id=job_id)
    return get_state(db, user, job_id)


def start_refine(db: Session, user: User, job_id: int, request: str) -> dict[str, Any]:
    request = (request or "").strip()
    if not 3 <= len(request) <= 1000:
        raise HTTPException(status_code=422, detail="Describe the change in a sentence or two (3 to 1,000 characters).")
    if db.query(TailoredResume).filter_by(user_id=user.id, job_id=job_id).first() is None:
        raise HTTPException(status_code=404, detail="Write the resume for this job first.")
    require_model()
    start_task(db, user, "refine", job_id=job_id, payload={"request": request})
    return get_state(db, user, job_id)


def start_import(db: Session, user: User, text: str, *, ai: bool = True) -> dict[str, Any]:
    """Read an uploaded resume. The instant reading (resume_parse, no model, free) is saved straight away and synced
    to the Jobs matching profile, so the user sees their details in seconds. Then, when a model is configured and
    `ai` is on, an AI pass is queued that refines it (paid; the first is free; refunded when it adds nothing).

    -> { profile, source, usable, costs, imported, warnings, sync, task: Task | None }"""
    text = (text or "").strip()[:200_000]
    if len(text) < 80:
        raise HTTPException(status_code=422, detail="That file has too little text to read a resume from.")
    parsed = resume_parse.parse(text)
    from src.jobify.resume.file_import import parse_resume

    stated_years = parse_resume(text)["yearsOfExperience"]
    found = bool(parsed.basics.name or parsed.experience or parsed.projects or parsed.skills or parsed.education)
    queue_ai = ai and llm_mod.llm_configured()
    if not found and not queue_ai:
        raise HTTPException(status_code=422, detail="We couldn't find readable resume details in that file. "
                                                    "Check it's your resume, or fill the profile in by hand.")
    out: dict[str, Any] = {"task": None, "warnings": [], "sync": None}
    current, source = get_profile(db, user)
    thin = not (parsed.basics.name or parsed.experience or parsed.projects)
    if found and thin and (current.experience or current.projects):
        # Only skills/education came out (a cover letter, a scan): never replace a real profile with that. The skills
        # still reach Jobs matching, which only ever adds.
        out.update(profile_out(current, source), sync=resume_sync.sync_matching(db, user, parsed, stated_years=stated_years),
                   notice="We only found skills in that file, so your saved resume profile was kept as it is.")
        found = False
        queue_ai = False
    elif found:
        profile = store_import(db, user.id, parsed)
        out.update(profile_out(profile, "saved"), warnings=intake.warnings_for(profile, text),
                   sync=resume_sync.sync_matching(db, user, profile, stated_years=stated_years))
    else:                                                    # let the AI try without replacing the current profile
        out.update(profile_out(current, source))
    if queue_ai:
        row = db.query(ResumeProfile).filter_by(user_id=user.id).first()
        try:   # the text waits in the task row only while it runs; the model sees at most MAX_PROMPT_LINES lines anyway
            out["task"] = task_out(start_task(db, user, "import", payload={"text": text[:AI_TEXT_CHARS],
                                                                          "base": _digest(row.data if row else "")}))
        except HTTPException as exc:
            if exc.status_code not in (402, 503):
                raise
            out["notice"] = _http_message(exc.detail)
            if exc.status_code == 503:
                failed = (db.query(ResumeTask).filter_by(user_id=user.id, kind="import")
                          .order_by(ResumeTask.id.desc()).first())
                out["task"] = task_out(failed) if failed else None
    elif found:
        out["notice"] = "Your resume was read and saved. AI refinement isn't configured right now."
    return out


def edit_unit(db: Session, user: User, job_id: int, unit_id: str, text: str) -> dict[str, Any]:
    """The user's own edit of one unit: free, undoable, and fact-checked again."""
    row = db.query(TailoredResume).filter_by(user_id=user.id, job_id=job_id).first()
    job = db.get(Job, job_id)
    if row is None or job is None:
        raise HTTPException(status_code=404, detail="No resume for this job yet.")
    units = json.loads(row.units)
    target = next((u for u in units if u["id"] == unit_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="That part of the resume doesn't exist.")
    text = (text or "").strip()[:4000]
    if text == target["text"]:
        return resume_out(row)
    profile, _ = get_profile(db, user)
    extracted = pipeline.Extracted.model_validate_json(row.extracted)
    checked = {k: v for k, v in target.items() if k not in ("unverified", "weak", "repaired", "sources")} | {"text": text}
    if unit_id not in ("skills", "languages") and (flagged := Grounding(profile, extracted.model_dump()).check(text).flagged()):
        checked["unverified"] = flagged
    row.history = json.dumps(_push_history(row, "edited"))
    row.units = json.dumps([checked if u["id"] == unit_id else u for u in units])
    db.commit()
    return resume_out(row)


def undo(db: Session, user: User, job_id: int) -> dict[str, Any]:
    row = db.query(TailoredResume).filter_by(user_id=user.id, job_id=job_id).first()
    history = json.loads(row.history or "[]") if row else []
    if row is None or not history:
        raise HTTPException(status_code=409, detail="Nothing to undo.")
    row.units = json.dumps(history.pop()["units"])
    row.history = json.dumps(history)
    db.commit()
    return resume_out(row)
