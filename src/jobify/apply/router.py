"""Authenticated settings and answer-bank endpoints for web and mobile."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from src.api.contract import paginate
from src.api.deps import CURRENT_USER, DB_SESSION
from src.core.models import User

from . import review, service, submission, tasks
from .schemas import (
    AnswerInput,
    CompleteApplyTask,
    ConsentInput,
    ConsentKind,
    EeoInput,
    ProfileInput,
    ReviewApproval,
    ReviewEdit,
    SettingsInput,
    SubmissionApproval,
)


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/apply", tags=["apply"], dependencies=[Depends(no_store)])


@router.get("/profile")
def get_profile(user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.get_profile(db, user)


@router.put("/profile")
def put_profile(payload: ProfileInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.save_profile(db, user, payload)


@router.get("/profile/eeo")
def get_eeo(user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.get_eeo(db, user)


@router.put("/profile/eeo")
def put_eeo(payload: EeoInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.save_eeo(db, user, payload)


@router.get("/settings")
def get_settings(user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.get_settings(db, user)


@router.put("/settings")
def put_settings(payload: SettingsInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.save_settings(db, user, payload)


@router.get("/consents")
def get_consents(user: User = CURRENT_USER, db: Session = DB_SESSION):
    return {"items": service.consents(db, user)}


@router.put("/consents/{kind}")
def put_consent(kind: ConsentKind, payload: ConsentInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.save_consent(db, user, kind, payload)


@router.get("/answers")
def get_answers(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
                user: User = CURRENT_USER, db: Session = DB_SESSION):
    query = service.answer_query(db, user)
    return paginate(query, page, pageSize, lambda answer: answer.to_dict())


@router.put("/answers")
def put_answer(payload: AnswerInput, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return service.save_answer(db, user, payload)


@router.post("/reviews/{job_id:int}")
def prepare_review(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return review.prepare(db, user, job_id)


@router.put("/reviews/{job_id:int}")
def edit_review(job_id: int, payload: ReviewEdit, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return review.edit(db, user, job_id, payload.revision, payload.fields)


@router.post("/reviews/{job_id:int}/approve")
def approve_review(job_id: int, payload: ReviewApproval, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return review.approve(db, user, job_id, payload.revision)


@router.post("/reviews/{job_id:int}/discard", status_code=204)
def discard_review(job_id: int, payload: ReviewApproval, user: User = CURRENT_USER, db: Session = DB_SESSION):
    review.discard(db, user, job_id, payload.revision)


@router.get("/reviews/{job_id:int}/submission")
def submission_status(job_id: int, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return {"run": submission.status(db, user, job_id)}


@router.post("/reviews/{job_id:int}/submission/preview")
def preview_submission(job_id: int, payload: ReviewApproval, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return submission.prepare(db, user, job_id, payload.revision)


@router.post("/reviews/{job_id:int}/submission/confirm")
def confirm_submission(job_id: int, payload: SubmissionApproval, user: User = CURRENT_USER, db: Session = DB_SESSION):
    return submission.confirm(db, user, job_id, payload)


@router.get("/tasks")
def list_tasks(page: int = Query(1, ge=1), pageSize: int = Query(20, ge=1, le=100),
               user: User = CURRENT_USER, db: Session = DB_SESSION):
    return tasks.list_open(db, user, page, pageSize)


@router.post("/tasks/{task_id:int}/complete", status_code=204)
def complete_task(task_id: int, payload: CompleteApplyTask, user: User = CURRENT_USER, db: Session = DB_SESSION):
    tasks.complete(db, user, task_id, payload.basis)
