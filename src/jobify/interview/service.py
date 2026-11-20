"""Interview Coach: storage, credits and the paid runs around coach.py.

  prep pack   a ResumeTask of kind "interview" (charged `interview_prep`, queued, refunded on failure or timeout; the
              same queue, capacity check and deadline as the other resume runs, src/jobify/resume/studio.py)
  practice    one answer scored in the request (charged `interview_answer`): the rubric always comes back; the credits
              are restored when the AI feedback fails, and the rubric is still shown
Everything is scoped to the signed-in user.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.jobify.interview import coach
from src.jobify.resume import studio
from src.jobify.resume.tailoring import llm as llm_mod
from src.jobify.resume.tailoring import posting_cache
from src.models import Application, InterviewAnswer, InterviewPrep, Job, ResumeTask, User
from src.services.credit_service import CREDIT_COSTS, add_credits, deduct_credits

log = logging.getLogger(__name__)

ANSWER_MIN_CHARS, ANSWER_MAX_CHARS = 20, 5000
ANSWER_TIMEOUT_S = 40.0
HISTORY_PER_QUESTION = 5


def costs() -> dict[str, int]:
    return {"prep": CREDIT_COSTS["interview_prep"], "answer": CREDIT_COSTS["interview_answer"]}


def _pack(row: InterviewPrep | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {**json.loads(row.pack or "{}"), "updatedAt": row.updated_at.isoformat() if row.updated_at else None}


def _attempts(db: Session, user: User, job_id: int) -> dict[str, list[dict]]:
    rows = (db.query(InterviewAnswer).filter_by(user_id=user.id, job_id=job_id)
            .order_by(InterviewAnswer.id.desc()).limit(200).all())
    out: dict[str, list[dict]] = {}
    for r in rows:
        bucket = out.setdefault(r.question_id, [])
        if len(bucket) < HISTORY_PER_QUESTION:
            bucket.append({"id": r.id, "score": r.score, "at": r.created_at.isoformat() if r.created_at else None})
    return out


def readiness(pack: dict | None, attempts: dict[str, list[dict]]) -> int:
    """0..100: the best score per question, averaged over every question (an unpractised question counts as 0)."""
    questions = (pack or {}).get("questions") or []
    if not questions:
        return 0
    best = [max((a["score"] for a in attempts.get(q["id"], [])), default=0) for q in questions]
    return round(sum(best) / len(best))


def state(db: Session, user: User, job_id: int) -> dict[str, Any]:
    job = studio._job_or_404(db, job_id)
    row = db.query(InterviewPrep).filter_by(user_id=user.id, job_id=job_id).first()
    latest = (db.query(ResumeTask).filter(ResumeTask.user_id == user.id, ResumeTask.job_id == job_id,
                                          ResumeTask.kind == "interview").order_by(ResumeTask.id.desc()).first())
    studio._reap_if_stale(db, latest)
    profile, _ = studio.get_profile(db, user)
    attempts = _attempts(db, user, job_id)
    pack = _pack(row)
    out: dict[str, Any] = {"jobId": job_id, "job": {"title": job.title, "company": job.company}, "costs": costs(),
                           "usable": profile.usable(), "task": studio.task_out(latest, db) if latest else None,
                           "attempts": attempts, "readiness": readiness(pack, attempts)}
    if latest and latest.status in studio.ACTIVE:
        out["status"] = latest.status
    elif row is not None:
        out["status"] = "done"
    else:
        out["status"] = "failed" if latest and latest.status == "failed" else "none"
    if pack is not None:
        out["pack"] = pack
    return out


def start(db: Session, user: User, job_id: int, *, regenerate: bool = False) -> dict[str, Any]:
    studio._job_or_404(db, job_id)
    if not regenerate and db.query(InterviewPrep.id).filter_by(user_id=user.id, job_id=job_id).first() is not None:
        return state(db, user, job_id)                                    # already built and paid for
    profile, _ = studio.get_profile(db, user)
    if not profile.usable():
        raise HTTPException(status_code=422, detail="Upload your resume first: the coach builds your answers from it.")
    studio.require_model()
    studio.start_task(db, user, "interview", job_id=job_id)
    return state(db, user, job_id)


async def run_prep(db: Session, t: ResumeTask, llm: llm_mod.JsonLLM) -> bool:
    """Worker side (called by studio.run_task for kind "interview"). False = nothing produced (credits restored)."""
    job = db.get(Job, t.job_id)
    user = db.get(User, t.user_id)
    profile, _ = studio.get_profile(db, user)
    if job is None or not profile.usable():
        return False
    extracted = await posting_cache.read(llm, studio.posting_text(job))
    pack = await coach.build_pack(llm, profile, extracted, job_title=job.title or "", company=job.company)
    row = db.query(InterviewPrep).filter_by(user_id=t.user_id, job_id=t.job_id).first()
    if row is None:
        db.add(InterviewPrep(user_id=t.user_id, job_id=t.job_id, pack=json.dumps(pack)))
    else:
        row.pack = json.dumps(pack)
    n = len(pack["questions"])
    t.reply = f"Prepared {n} likely questions, {len(pack['stories'])} stories and {len(pack['gaps'])} honest answers for gaps."
    return True


async def practice(db: Session, user: User, job_id: int, question_id: str, answer: str,
                   llm: llm_mod.JsonLLM | None = None) -> dict[str, Any]:
    """Score one practice answer. Charged up front; restored if the AI feedback fails (the rubric is returned anyway)."""
    answer = (answer or "").strip()
    if not ANSWER_MIN_CHARS <= len(answer) <= ANSWER_MAX_CHARS:
        raise HTTPException(status_code=422, detail="Write or say your answer first (a few sentences, at most 5,000 characters).")
    job = studio._job_or_404(db, job_id)
    row = db.query(InterviewPrep).filter_by(user_id=user.id, job_id=job_id).first()
    question = next((q for q in (_pack(row) or {}).get("questions", []) if q.get("id") == question_id), None)
    if question is None:
        raise HTTPException(status_code=404, detail="That question isn't in your prep pack for this job.")
    if llm is None:
        studio.require_model()
    cost = CREDIT_COSTS["interview_answer"]
    deduct_credits(db, user.id, cost, action="interview_answer", reference_id=f"{job_id}:{question_id}")   # 402 when short
    db.commit()
    profile, _ = studio.get_profile(db, user)
    restored, error = False, None
    try:
        result = await asyncio.wait_for(
            coach.feedback(llm or llm_mod.ChatChainLLM(), profile, question, answer, job_title=job.title or "", company=job.company),
            timeout=ANSWER_TIMEOUT_S)
    except (TimeoutError, llm_mod.LLMUnavailableError, llm_mod.LLMBadOutputError) as exc:
        log.info("interview feedback failed (%s): returning the rubric only", type(exc).__name__)
        db.rollback()
        add_credits(db, user.id, cost, action="interview_answer_refund", reference_id=f"{job_id}:{question_id}",
                    notes="AI feedback failed")
        restored, error = True, "The AI coach couldn't answer this time, so your credits were restored. Your score below is still accurate."
        result = {**coach.rubric(question, answer), "strengths": [], "fixes": [], "improved": "", "placeholders": [], "improvedWithheld": False}
    rec = InterviewAnswer(user_id=user.id, job_id=job_id, question_id=question_id, answer=answer,
                          result=json.dumps(result), score=int(result["overall"]))
    db.add(rec)
    db.commit()
    attempts = _attempts(db, user, job_id)
    return {"feedback": result, "creditsCharged": 0 if restored else cost, "restored": restored, "error": error,
            "attempts": attempts, "readiness": readiness(_pack(row), attempts)}


def answer_detail(db: Session, user: User, job_id: int, answer_id: int) -> dict[str, Any]:
    rec = db.query(InterviewAnswer).filter_by(id=answer_id, user_id=user.id, job_id=job_id).first()
    if rec is None:
        raise HTTPException(status_code=404, detail="Answer not found")
    return {"id": rec.id, "questionId": rec.question_id, "answer": rec.answer, "feedback": json.loads(rec.result or "{}"),
            "at": rec.created_at.isoformat() if rec.created_at else None}


def overview(db: Session, user: User) -> dict[str, Any]:
    """Jobs to prepare for: every application at the interview stage (with a job), then every job already prepped."""
    items: dict[int, dict[str, Any]] = {}
    apps = (db.query(Application).filter(Application.user_id == user.id, Application.kanban_stage == "interview",
                                         Application.job_id.isnot(None)).all())
    preps = {p.job_id: p for p in db.query(InterviewPrep).filter_by(user_id=user.id).all()}
    job_ids = {a.job_id for a in apps} | set(preps)
    jobs = {j.id: j for j in db.query(Job).filter(Job.id.in_(job_ids)).all()} if job_ids else {}
    for jid in [*(a.job_id for a in apps), *preps]:
        job = jobs.get(jid)
        if job is None or jid in items:
            continue
        pack = _pack(preps.get(jid))
        attempts = _attempts(db, user, jid) if pack else {}
        items[jid] = {"jobId": jid, "title": job.title, "company": job.company,
                      "interviewStage": any(a.job_id == jid for a in apps), "prepared": pack is not None,
                      "questions": len((pack or {}).get("questions", [])), "readiness": readiness(pack, attempts),
                      "updatedAt": (pack or {}).get("updatedAt")}
    return {"items": list(items.values()), "costs": costs()}
