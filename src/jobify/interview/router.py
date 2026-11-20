"""Interview Coach routes (logic in service.py and coach.py). All per-user.

  GET  /api/me/interviews                          jobs to prepare for (interview-stage applications + prepped jobs)
  GET  /api/jobs/{id}/interview                    state: pack, run status, practice history, readiness, costs
  POST /api/jobs/{id}/interview[?regenerate=true]  build the prep pack (paid, queued) -> state (202)
  POST /api/jobs/{id}/interview/answers            {questionId, answer} -> rubric score + AI feedback (paid)
  GET  /api/jobs/{id}/interview/answers/{answerId} one earlier attempt, with its feedback
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.deps import CURRENT_USER, DB_SESSION
from src.core.analytics import capture
from src.jobify.interview import service
from src.models import User

router = APIRouter(tags=["Jobify"])


class AnswerBody(BaseModel):
    questionId: str = Field(min_length=1, max_length=16)
    answer: str = Field(max_length=service.ANSWER_MAX_CHARS + 200)


@router.get("/api/me/interviews")
def list_interviews(user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return service.overview(db, user)


@router.get("/api/jobs/{job_id:int}/interview")
def get_interview(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return service.state(db, user, job_id)


@router.post("/api/jobs/{job_id:int}/interview", status_code=202)
def start_interview(job_id: int, regenerate: bool = False, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    out = service.start(db, user, job_id, regenerate=regenerate)
    capture("interview_prep_started", {"regenerate": regenerate})
    return out


@router.post("/api/jobs/{job_id:int}/interview/answers")
async def practice_answer(job_id: int, body: AnswerBody, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    out = await service.practice(db, user, job_id, body.questionId, body.answer)
    capture("interview_answer_scored", {"restored": out["restored"], "score_band": out["feedback"]["overall"] // 20 * 20})
    return out


@router.get("/api/jobs/{job_id:int}/interview/answers/{answer_id:int}")
def get_answer(job_id: int, answer_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION) -> dict[str, Any]:
    return service.answer_detail(db, user, job_id, answer_id)
