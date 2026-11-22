"""Admission control for the paid resume runs: say "busy" before charging, instead of queueing work that can't finish.

Why it exists: runs wait in one queue for a few worker slots, and `studio.STALE_AFTER` (3 minutes) fails and refunds
any run that hasn't finished by then. Without a gate, a burst of users all get charged, wait, and are refunded: a
bad experience that looks like an outage. With it, the user who can't be served in time gets an honest "busy, try in
N minutes" and is never charged; everyone already accepted finishes inside the window.

The numbers come from the database (ResumeTask rows), so it works from the serverless API with no extra service. The
per-run time is measured from recently finished runs, falling back to RESUME_AVG_SECONDS.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.config import settings
from src.models import ResumeTask

SAMPLE = 20                                           # finished runs used to measure the real duration
MIN_SECONDS, MAX_SECONDS = 5, 120                    # a run stops at resume_run_deadline_s (90 s)
_STALE = timedelta(minutes=3)                         # keep equal to studio.STALE_AFTER (a test pins it)


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _fresh(q, now: datetime):
    """Runs the reaper hasn't failed yet. Older ones are dead weight, not backlog."""
    return q.filter(ResumeTask.created_at >= now - _STALE)


def average_seconds(db: Session) -> int:
    """Seconds one run takes: the median of the last finished runs, else the configured estimate."""
    rows = (db.query(ResumeTask.started_at, ResumeTask.finished_at)
            .filter(ResumeTask.status == "done", ResumeTask.started_at.isnot(None), ResumeTask.finished_at.isnot(None))
            .order_by(ResumeTask.id.desc()).limit(SAMPLE).all())
    spans = sorted((f - s).total_seconds() for s, f in rows if f >= s)
    seconds = spans[len(spans) // 2] if len(spans) >= 5 else settings.resume_avg_seconds
    return int(min(max(seconds, MIN_SECONDS), MAX_SECONDS))


def wait_seconds(queued_ahead: int, running: int, avg: int, slots: int | None = None) -> int:
    """Estimated seconds until a run with `queued_ahead` runs in front of it starts, with `slots` workers."""
    slots = max(1, slots or settings.resume_worker_slots)
    free = max(0, slots - running)
    if queued_ahead < free:
        return 0
    return math.ceil((queued_ahead - free + 1) / slots) * avg


def snapshot(db: Session) -> dict[str, int]:
    now = _now()
    queued = _fresh(db.query(ResumeTask).filter(ResumeTask.status == "queued"), now).count()
    running = _fresh(db.query(ResumeTask).filter(ResumeTask.status == "running"), now).count()
    return {"queued": queued, "running": running, "avgSeconds": average_seconds(db)}


def _busy(message: str, retry_after: int) -> HTTPException:
    retry_after = max(30, int(retry_after))
    return HTTPException(
        status_code=503,
        detail={"code": "BUSY", "message": message, "retryAfterSeconds": retry_after},
        headers={"Retry-After": str(retry_after)},
    )


def admit(db: Session) -> None:
    """Raise 503 BUSY (before any charge) when a new run couldn't be finished inside the stale window."""
    now = _now()
    snap = snapshot(db)
    queued, running, avg = snap["queued"], snap["running"], snap["avgSeconds"]
    if running == 0 and queued:                       # nothing is running: is the oldest queued run just new, or stuck?
        oldest = _fresh(db.query(ResumeTask).filter(ResumeTask.status == "queued"), now).order_by(ResumeTask.id).first()
        if oldest is not None and oldest.created_at and (now - oldest.created_at).total_seconds() > settings.resume_stuck_after_s:
            raise _busy("Resume writing is temporarily unavailable. You weren't charged. Please try again in a few minutes.", 300)
    wait = wait_seconds(queued, running, avg)
    if queued >= settings.resume_queue_max or wait > settings.resume_max_wait_s:
        minutes = max(1, round(wait / 60))
        raise _busy(f"Resume writing is very busy right now (about {minutes} min wait). You weren't charged. Please try again shortly.", wait)


_ADMISSION_KEY = 7_314_201                            # Postgres advisory-lock id for "a resume run is being admitted"
_local_lock = threading.Lock()                         # same guarantee for one process (SQLite in dev and tests)


@contextmanager
def admission(db: Session) -> Iterator[None]:
    """Check capacity and hold the admission lock until the caller commits the new run.

    Checking and inserting as two steps lets a burst all pass the check before any of them is counted: 25 users
    pressing the button together would all be admitted (found by the 25-user load test). On Postgres the lock is
    transaction-scoped (`pg_advisory_xact_lock`), so it releases on commit or rollback and is safe through the
    transaction pooler; elsewhere an in-process lock does the same job. The critical section is short: one count,
    one insert, one credit debit, one commit."""
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _ADMISSION_KEY})
        admit(db)
        yield
        return
    with _local_lock:
        admit(db)
        yield


def queue_info(db: Session, task: ResumeTask) -> dict[str, Any] | None:
    """Where a queued run stands, for the polling UI: its place in line and a rough wait."""
    if task.status != "queued":
        return None
    snap = snapshot(db)
    ahead = _fresh(db.query(ResumeTask).filter(ResumeTask.status == "queued", ResumeTask.id < task.id), _now()).count()
    return {"position": ahead + 1, "etaSeconds": wait_seconds(ahead, snap["running"], snap["avgSeconds"]) + snap["avgSeconds"]}
