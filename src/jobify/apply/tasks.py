"""Account-scoped work items for employer steps that need the candidate."""

import hashlib
import json
from datetime import datetime, timedelta
from typing import Literal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from src.api.contract import iso_utc, paginate, scoped
from src.core.models import User
from src.core.models.apply import ApplyRun, ApplyTask

from .service import lock_user

TaskKind = Literal["manual_form", "review_form", "check_receipt"]
TASK_TTL = timedelta(hours=48)


def _digest(details: list[str]) -> str:
    return hashlib.sha256(json.dumps(details, sort_keys=True).encode()).hexdigest()


def open_task(db: Session, run: ApplyRun, kind: TaskKind, details: list[str]) -> None:
    """Write in the same transaction as the run while holding its owner's lock."""
    basis = _digest([run.board, run.posting_id, *details]) if kind == "manual_form" else run.preview_revision
    row = db.query(ApplyTask).filter_by(user_id=run.user_id, run_id=run.id, kind=kind).one_or_none()
    if row is not None and row.basis == basis:
        return
    if row is None:
        row = ApplyTask(user_id=run.user_id, run_id=run.id, kind=kind)
        db.add(row)
    now = datetime.utcnow()
    row.basis = basis
    row.details = json.dumps(details)
    row.created_at, row.expires_at, row.completed_at = now, now + TASK_TTL, None


def sync_form(db: Session, run: ApplyRun, blocked: list[str]) -> None:
    kinds = ["review_form"] if blocked else ["review_form", "manual_form"]
    db.query(ApplyTask).filter(
        ApplyTask.user_id == run.user_id, ApplyTask.run_id == run.id, ApplyTask.kind.in_(kinds),
        ApplyTask.completed_at.is_(None),
    ).update({ApplyTask.completed_at: datetime.utcnow()})
    if blocked:
        open_task(db, run, "manual_form", blocked)


def _item(row: tuple[ApplyTask, ApplyRun]) -> dict:
    task, run = row
    form = json.loads(run.form)
    return {
        "id": task.id,
        "basis": task.basis,
        "kind": task.kind,
        "jobId": run.job_id,
        "title": form["title"],
        "company": form["company"],
        "details": json.loads(task.details),
        "expiresAt": iso_utc(task.expires_at),
        "postingUrl": f"https://job-boards.greenhouse.io/{run.board}/jobs/{run.posting_id}",
    }


def list_open(db: Session, user: User, page: int, page_size: int) -> dict:
    query = scoped(db.query(ApplyTask, ApplyRun), ApplyTask, user).join(
        ApplyRun, (ApplyRun.id == ApplyTask.run_id) & (ApplyRun.user_id == ApplyTask.user_id),
    ).filter(ApplyTask.completed_at.is_(None), ApplyTask.expires_at > datetime.utcnow())
    return paginate(query.order_by(ApplyTask.created_at.desc(), ApplyTask.id.desc()), page, page_size, _item)


def complete(db: Session, user: User, task_id: int, basis: str) -> None:
    lock_user(db, user)
    task = scoped(db.query(ApplyTask), ApplyTask, user).filter_by(id=task_id).one_or_none()
    if task is None:
        raise HTTPException(404, "Needs-you item not found")
    if task.basis != basis:
        raise HTTPException(409, "This item changed. Reload the queue before marking it done.")
    if task.completed_at is None:
        now = datetime.utcnow()
        if task.expires_at <= now:
            raise HTTPException(409, "This Needs-you item expired.")
        task.completed_at = now
    db.commit()


def close_unsent(db: Session, user: User) -> None:
    scoped(db.query(ApplyTask), ApplyTask, user).filter(
        ApplyTask.kind.in_(("manual_form", "review_form")), ApplyTask.completed_at.is_(None),
    ).update({ApplyTask.completed_at: datetime.utcnow()})
