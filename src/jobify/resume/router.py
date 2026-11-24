"""Resume studio endpoints: the structured profile, and a resume written for one job. Thin; logic in
src/jobify/resume/studio.py.

AI runs (import, tailor, refine) are charged up front, queued for the worker and polled; credits come back when a
run fails or produces nothing. Nothing here sends or applies anywhere (CLAUDE.md section 1).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.core.analytics import capture
from src.jobify.onboarding import service as onboarding
from src.jobify.resume import file_import as resume_import
from src.jobify.resume import linkedin_import
from src.jobify.resume import studio as resume_studio
from src.jobify.resume.profile_import_router import _within_limit
from src.models import User

_FILE = File(...)
router = APIRouter(prefix="/api", tags=["Jobify"])


class RefineBody(BaseModel):
    request: str = Field(max_length=1000)


class TextBody(BaseModel):
    text: str = Field(max_length=20_000)


class OnboardingBody(BaseModel):
    answers: onboarding.Answers
    completed: bool = False


class UnitBody(BaseModel):
    text: str = Field(max_length=4000)


class PointerBody(BaseModel):
    status: str = Field(max_length=16)


@router.get("/me/resume-profile")
def get_profile(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    profile, source = resume_studio.get_profile(db, user)
    return resume_studio.profile_out(profile, source)


@router.put("/me/resume-profile")
def put_profile(data: dict[str, Any] = Body(...), user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return resume_studio.profile_out(resume_studio.save_profile(db, user, data), "saved")


@router.post("/me/resume-profile/import", status_code=202)
async def import_resume(file: UploadFile = _FILE, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    """Save an instant local read; optionally queue an AI check without delaying the profile."""
    if not _within_limit(user.id):
        raise HTTPException(status_code=429, detail="Too many resume imports. Try again in a little while.")
    data = await file.read(resume_import.MAX_BYTES + 1)
    try:
        text, _pages = resume_import.extract_text(file.filename or "", data)
    except resume_import.ResumeError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    task = resume_studio.start_import(db, user, text)
    capture("resume_import_started", {"import_source": "file"})
    return task


@router.post("/me/resume-profile/import-text", status_code=202)
def import_text(body: TextBody, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    """Read pasted resume text immediately, with an optional queued AI check."""
    if not _within_limit(user.id):
        raise HTTPException(status_code=429, detail="Too many resume imports. Try again in a little while.")
    task = resume_studio.start_import(db, user, body.text)
    capture("resume_import_started", {"import_source": "text"})
    return task


@router.get("/me/onboarding")
def get_onboarding(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return onboarding.get(db, user)


@router.put("/me/onboarding")
def put_onboarding(body: OnboardingBody, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    result = onboarding.save(db, user, body.answers, body.completed)
    if body.completed:
        capture("onboarding_completed")
    return result


@router.post("/me/resume-profile/import-linkedin")
async def import_linkedin(file: UploadFile = _FILE, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    """Read the user's own LinkedIn data export (ZIP) into a profile PREVIEW. Free, local, no model. Nothing is saved:
    the client shows it for review and saves through PUT /me/resume-profile."""
    if not _within_limit(user.id):
        raise HTTPException(status_code=429, detail="Too many imports. Try again in a little while.")
    data = await file.read(linkedin_import.MAX_ZIP_BYTES + 1)
    try:
        reading = linkedin_import.read_export(data)
    except resume_import.ResumeError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return {**resume_studio.profile_out(reading.profile, "linkedin"), "warnings": reading.warnings, "found": reading.found}


@router.get("/me/resume-tasks/{task_id:int}")
def get_task(task_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return resume_studio.get_task(db, user, task_id)


@router.get("/jobs/{job_id:int}/resume")
def get_resume(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return resume_studio.get_state(db, user, job_id)


@router.post("/jobs/{job_id:int}/resume", status_code=202)
def write_resume(job_id: int, regenerate: bool = False, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    task = resume_studio.start_tailor(db, user, job_id, regenerate=regenerate)
    capture("resume_tailoring_started", {"regenerate": regenerate})
    return task


@router.post("/jobs/{job_id:int}/resume/auto")
def auto_resume(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    """One click: a complete resume for this job built by rules from the user's own profile. Free, instant, no model."""
    state = resume_studio.auto_tailor(db, user, job_id)
    report = (state.get("resume") or {}).get("report") or {}
    capture("resume_auto_tailored", {"changes": len(report.get("changes", [])),
                                     "score_gain": (report.get("after") or {}).get("total", 0) - (report.get("before") or {}).get("total", 0)})
    return state


@router.get("/me/resumes")
def list_resumes(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    """The user's resume versions (one per job), newest first."""
    return resume_studio.versions(db, user)


@router.post("/jobs/{job_id:int}/resume/refine", status_code=202)
def refine_resume(job_id: int, body: RefineBody, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    task = resume_studio.start_refine(db, user, job_id, body.request)
    capture("resume_refinement_started", {"request_length": len(body.request)})
    return task


@router.patch("/jobs/{job_id:int}/resume/units/{unit_id:path}")
def edit_unit(job_id: int, unit_id: str, body: UnitBody, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return resume_studio.edit_unit(db, user, job_id, unit_id, body.text)


@router.post("/jobs/{job_id:int}/resume/undo")
def undo_resume(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return resume_studio.undo(db, user, job_id)


# ── ATS pointers: improve the user's own resume for one job, never a new resume ─────────────────────────────

@router.get("/jobs/{job_id:int}/ats")
def ats_preview(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    """Free and instant: the ATS estimate, keyword coverage and top rule-based pointers. No model, no credits."""
    return resume_studio.ats_preview(db, user, job_id)


@router.get("/jobs/{job_id:int}/resume-review")
def get_review(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return resume_studio.review_state(db, user, job_id)


@router.post("/jobs/{job_id:int}/resume-review", status_code=202)
def start_review(job_id: int, regenerate: bool = False, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    """Line-by-line pointers (paid, queued for the worker, polled through GET). Refunded when no line could be rewritten."""
    task = resume_studio.start_review(db, user, job_id, regenerate=regenerate)
    capture("resume_review_started", {"regenerate": regenerate})
    return task


@router.patch("/jobs/{job_id:int}/resume-review/pointers/{pointer_id:path}")
def mark_pointer(job_id: int, pointer_id: str, body: PointerBody, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return resume_studio.mark_pointer(db, user, job_id, pointer_id, body.status)
