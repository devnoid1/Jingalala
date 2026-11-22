"""Referral steps on an application: what the user asked, who answered, who referred them.

Private to the owner and append-only. Only an explicit click records anything: nothing here sends a message, reads mail,
changes the application's stage or touches credits. The follow-up reminder is derived when the timeline is read (no job, no
email): a request with no recorded reply or referral after `REMINDER_AFTER_DAYS` days is flagged until the user answers it,
records an outcome or dismisses it.
"""

import re
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.api.contract import scoped
from src.core.models import Application, ApplicationReferralEvent, NetworkPerson, User

REMINDER_AFTER_DAYS = 7
MAX_EVENTS = 100                         # per application: a pace limit, not a feature
MAX_AGE_DAYS = 5 * 366                   # a recorded date older than this is a typo
CLOCK_SKEW = timedelta(minutes=5)
ACTIONS = ("requested", "replied", "referred")
KEY = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class ReferralAction(BaseModel):
    """`kind` is what the user did, or `retracted` to undo a step (needs `corrects`). `corrects` replaces one earlier step."""

    kind: Literal["requested", "replied", "referred", "retracted"]
    idempotencyKey: str
    occurredAt: datetime | None = None
    personId: int | None = Field(default=None, ge=1, le=2_147_483_647)
    corrects: int | None = Field(default=None, ge=1, le=2_147_483_647)

    @field_validator("idempotencyKey")
    @classmethod
    def _key(cls, value: str) -> str:
        if not KEY.fullmatch(value):
            raise ValueError("idempotencyKey must be 8 to 64 letters, digits, dashes or underscores")
        return value


class ReminderDismissal(BaseModel):
    idempotencyKey: str
    requestId: int = Field(ge=1, le=2_147_483_647)

    @field_validator("idempotencyKey")
    @classmethod
    def _key(cls, value: str) -> str:
        return ReferralAction._key(value)


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _naive_utc(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def _owned_application(db: Session, user: User, application_id: int) -> Application:
    application = scoped(db.query(Application), Application, user).filter(Application.id == application_id).first()
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    return application


def _events(db: Session, user: User, application_id: int) -> list[ApplicationReferralEvent]:
    return (scoped(db.query(ApplicationReferralEvent), ApplicationReferralEvent, user)
            .filter(ApplicationReferralEvent.application_id == application_id)
            .order_by(ApplicationReferralEvent.occurred_at, ApplicationReferralEvent.id).all())


def _view(rows: list[ApplicationReferralEvent]) -> tuple[list[ApplicationReferralEvent], dict[int, ApplicationReferralEvent]]:
    """(steps that still stand, the later row that replaced or undid each earlier one)."""
    replaced = {row.target_id: row for row in rows if row.kind != "dismissed" and row.target_id}
    standing = [row for row in rows if row.kind in ACTIONS and row.id not in replaced]
    return standing, replaced


def _reminder(rows: list[ApplicationReferralEvent], standing: list[ApplicationReferralEvent], now: datetime) -> dict | None:
    requests = [row for row in standing if row.kind == "requested"]
    if not requests:
        return None
    latest = max(requests, key=lambda row: (row.occurred_at, row.id))
    answered = any(row.kind in ("replied", "referred") and row.occurred_at >= latest.occurred_at for row in standing)
    dismissed = any(row.kind == "dismissed" and row.target_id == latest.id for row in rows)
    due_at = latest.occurred_at + timedelta(days=REMINDER_AFTER_DAYS)
    if answered or dismissed or due_at > now:
        return None
    return {"requestId": latest.id, "requestedAt": latest.occurred_at.isoformat(), "dueAt": due_at.isoformat(),
            "daysWaiting": (now - latest.occurred_at).days}


def _people(db: Session, user: User, ids: set[int]) -> dict[int, dict]:
    if not ids:
        return {}
    rows = scoped(db.query(NetworkPerson), NetworkPerson, user).filter(NetworkPerson.id.in_(ids)).all()
    return {row.id: {"id": row.id, "name": row.name, "company": row.company} for row in rows}


def _step(row: ApplicationReferralEvent, people: dict, replaced: dict) -> dict:
    later = replaced.get(row.id)
    return {"id": row.id, "kind": row.kind, "occurredAt": row.occurred_at.isoformat(),
            "recordedAt": row.created_at.isoformat() if row.created_at else None,
            "person": people.get(row.person_id), "corrects": row.target_id,
            "status": "standing" if later is None else ("undone" if later.kind == "retracted" else "corrected"),
            "replacedBy": later.id if later else None}


def timeline(db: Session, user: User, application_id: int) -> dict:
    _owned_application(db, user, application_id)
    rows = _events(db, user, application_id)
    standing, replaced = _view(rows)
    shown = [row for row in rows if row.kind != "dismissed"]
    people = _people(db, user, {row.person_id for row in shown if row.person_id})
    return {"applicationId": application_id, "events": [_step(row, people, replaced) for row in shown],
            "reminder": _reminder(rows, standing, _now()), "reminderAfterDays": REMINDER_AFTER_DAYS}


def _same(row: ApplicationReferralEvent, kind: str, person_id, target_id, occurred_at) -> bool:
    return (row.kind == kind and row.person_id == person_id and row.target_id == target_id
            and (occurred_at is None or row.occurred_at == occurred_at))


def _record(db: Session, user: User, application_id: int, key: str, kind: str, person_id, target_id, occurred_at,
            rows: list[ApplicationReferralEvent]) -> tuple[ApplicationReferralEvent, bool]:
    """Insert one event, or return the one already stored under this key. (event, created)."""
    for row in rows:
        if row.idempotency_key == key:
            if not _same(row, kind, person_id, target_id, occurred_at):
                raise HTTPException(status_code=409, detail="That key was already used for a different action")
            return row, False
    if len(rows) >= MAX_EVENTS:
        raise HTTPException(status_code=409, detail="This application has reached its limit of referral entries")
    row = ApplicationReferralEvent(user_id=user.id, application_id=application_id, kind=kind, person_id=person_id,
                                   target_id=target_id, idempotency_key=key, occurred_at=occurred_at or _now())
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()                                   # two identical clicks raced: the other one won
        winner = (scoped(db.query(ApplicationReferralEvent), ApplicationReferralEvent, user)
                  .filter_by(application_id=application_id, idempotency_key=key).first())
        if winner is None or not _same(winner, kind, person_id, target_id, occurred_at):
            raise HTTPException(status_code=409, detail="That key was already used for a different action") from None
        return winner, False
    return row, True


def _check_time(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    moment = _naive_utc(value)
    now = _now()
    if moment > now + CLOCK_SKEW:
        raise HTTPException(status_code=422, detail="The date can't be in the future")
    if moment < now - timedelta(days=MAX_AGE_DAYS):
        raise HTTPException(status_code=422, detail="That date is too far in the past")
    return min(moment, now)


def record(db: Session, user: User, application_id: int, action: ReferralAction) -> tuple[dict, bool]:
    """Add one user-confirmed step. Returns (timeline, created); a repeated key returns the first result unchanged."""
    _owned_application(db, user, application_id)
    rows = _events(db, user, application_id)
    occurred_at = _check_time(action.occurredAt)
    if action.kind == "retracted" and (action.corrects is None or action.personId is not None or occurred_at is not None):
        raise HTTPException(status_code=422, detail="Undoing a step needs only the step to undo")
    if action.corrects is not None:
        _, replaced = _view(rows)
        target = next((row for row in rows if row.id == action.corrects and row.kind in ACTIONS), None)
        replay = next((row for row in rows if row.idempotency_key == action.idempotencyKey), None)
        if target is None:
            raise HTTPException(status_code=404, detail="Referral entry not found")
        if target.id in replaced and (replay is None or replaced[target.id].id != replay.id):
            raise HTTPException(status_code=409, detail="That entry was already corrected")
    if action.personId is not None and _people(db, user, {action.personId}).get(action.personId) is None:
        raise HTTPException(status_code=404, detail="Contact not found")
    _, created = _record(db, user, application_id, action.idempotencyKey, action.kind, action.personId, action.corrects,
                         occurred_at, rows)
    db.commit()
    return timeline(db, user, application_id), created


def dismiss_reminder(db: Session, user: User, application_id: int, payload: ReminderDismissal) -> tuple[dict, bool]:
    _owned_application(db, user, application_id)
    rows = _events(db, user, application_id)
    if not any(row.id == payload.requestId and row.kind == "requested" for row in rows):
        raise HTTPException(status_code=404, detail="Referral entry not found")
    _, created = _record(db, user, application_id, payload.idempotencyKey, "dismissed", None, payload.requestId, None, rows)
    db.commit()
    return timeline(db, user, application_id), created


def forget_deleted_people(db: Session, user: User) -> None:
    """Clear the contact reference on steps whose contact no longer exists. Call before committing any contact delete."""
    alive = scoped(db.query(NetworkPerson.id), NetworkPerson, user)
    (scoped(db.query(ApplicationReferralEvent), ApplicationReferralEvent, user)
     .filter(ApplicationReferralEvent.person_id.isnot(None), ~ApplicationReferralEvent.person_id.in_(alive))
     .update({ApplicationReferralEvent.person_id: None}, synchronize_session=False))


__all__ = ["ReferralAction", "ReminderDismissal", "dismiss_reminder", "forget_deleted_people", "record", "timeline"]
