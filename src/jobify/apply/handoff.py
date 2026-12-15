"""A draft is the durable outbox entry. Its state and credit reservation commit together.

Redis carries only a draft ID and the timestamp of that exact transition. A consumer
claims that version atomically. A lost publish can be replayed, a claimed send cannot.
The relay never chooses a job, authorizes a write, or opens an employer page.
"""
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from src.core.models.apply import ApplyDraft
from src.services import task_dispatch

TASKS = {"reading": "src.tasks.prepare_apply_draft", "submitting": "src.tasks.submit_apply_draft"}
STUCK_AFTER = timedelta(minutes=10)
# Longer than the reader hard limit. An active submit is always excluded from replay.
REDELIVER_AFTER = timedelta(minutes=3)
MAX_READER_CLAIMS = 2  # original read plus one recovery if the worker dies


def publish(draft, phase: str) -> bool:
    if draft.status != phase:
        return True  # a worker already advanced this draft
    return task_dispatch.send(TASKS[phase], args=[draft.id], kwargs={"version": draft.updated_at.isoformat()},
                              queue="apply", expires=int(REDELIVER_AFTER.total_seconds()))


def claim(db: Session, draft_id: int, phase: str, version: str | None) -> datetime | None:
    """Return the lease timestamp. Legacy messages lack a version during rolling deploys."""
    now = datetime.utcnow()
    query = update(ApplyDraft).where(ApplyDraft.id == draft_id, ApplyDraft.status == phase,
                                     ApplyDraft.updated_at > now - STUCK_AFTER)
    if version is not None:
        stamp = datetime.fromisoformat(version)
        query = query.where(ApplyDraft.updated_at == stamp)
        # Even a coarse platform clock must leave a different generation for duplicate readers.
        now = max(now, stamp + timedelta(microseconds=1))
    values = {"updated_at": now}
    if phase == "reading":
        query = query.where(ApplyDraft.reader_claims < MAX_READER_CLAIMS)
        values["reader_claims"] = ApplyDraft.reader_claims + 1
    elif phase == "submitting":
        values.update(status="sending", attempted_at=now)
    changed = db.execute(query.values(**values).execution_options(synchronize_session=False)).rowcount
    db.commit()
    db.expire_all()
    return now if changed else None


def recover(db: Session, *, limit: int = 100) -> dict[str, int]:
    """Republish pending messages after a broker outage and settle abandoned reservations."""
    from .drafts import _expire_stuck

    now = datetime.utcnow()
    rows = (db.query(ApplyDraft.id, ApplyDraft.status, ApplyDraft.updated_at)
            .filter(ApplyDraft.status.in_((*TASKS, "sending")), ApplyDraft.updated_at < now - REDELIVER_AFTER)
            .filter((ApplyDraft.status != "sending") | (ApplyDraft.updated_at < now - STUCK_AFTER))
            .filter((ApplyDraft.status != "reading") | (ApplyDraft.reader_claims < MAX_READER_CLAIMS)
                    | (ApplyDraft.updated_at < now - STUCK_AFTER))
            .order_by(ApplyDraft.updated_at, ApplyDraft.id).limit(limit).all())
    db.commit()  # release the database connection before contacting Redis
    counts = {"published": 0, "unavailable": 0, "expired": 0}
    for row in rows:
        if row.updated_at < now - STUCK_AFTER:
            draft = db.get(ApplyDraft, row.id)
            if draft and draft.updated_at == row.updated_at and draft.status == row.status:
                _expire_stuck(db, draft)
                counts["expired"] += 1
            db.commit()
        elif not counts["unavailable"]:
            counts["published" if publish(row, row.status) else "unavailable"] += 1
    return counts
