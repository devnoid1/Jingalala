"""Referral steps on an application: what the user asked, who answered, who referred them.

Private to the owner and append-only. Only an explicit click records anything: nothing here sends a message, reads mail,
changes the application's stage or touches credits. The follow-up reminder is derived when the timeline is read (no job, no
email): a request with no recorded reply or referral after `REMINDER_AFTER_DAYS` days is flagged until the user answers it,
records an outcome or dismisses it.

Reply suggestions (NET-13): inbox mail already linked to the application after a standing request is offered as "They
replied?". Only a link made by the application's tagged address or by a thread already on the application, from a sender
that did not fail authentication, is shown as a likely reply; a guessed link (sender address or company name) or a sender
that failed authentication is marked for review. Either way only the user's click records anything, and a suggestion can
only ever become "replied": an email is never taken as proof of a referral.
"""

import re
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.api.contract import scoped
from src.core.models import (
    Application,
    ApplicationReferralEvent,
    InboundRecruiterMessage,
    MailboxAccount,
    NetworkPerson,
    User,
)

REMINDER_AFTER_DAYS = 7
MAX_EVENTS = 100                         # per application: a pace limit, not a feature
MAX_AGE_DAYS = 5 * 366                   # a recorded date older than this is a typo
CLOCK_SKEW = timedelta(minutes=5)
ACTIONS = ("requested", "replied", "referred")
META = ("dismissed", "ignored")          # bookkeeping rows: a dismissed reminder, a suggestion marked "not related"
TRUSTED_LINKS = ("tag", "thread")
MAX_SUGGESTIONS = 5
KEY = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


class ReferralAction(BaseModel):
    """`kind` is what the user did, or `retracted` to undo a step (needs `corrects`). `corrects` replaces one earlier step."""

    kind: Literal["requested", "replied", "referred", "retracted", "ignored"]
    idempotencyKey: str
    messageId: int | None = Field(default=None, ge=1, le=2_147_483_647)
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
    replaced = {row.target_id: row for row in rows if row.kind not in META and row.target_id}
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
            "person": people.get(row.person_id), "corrects": row.target_id, "fromMessage": row.message_id is not None,
            "status": "standing" if later is None else ("undone" if later.kind == "retracted" else "corrected"),
            "replacedBy": later.id if later else None}


MAX_HISTORY = 20
MAX_FOLLOW_UPS = 50


def follow_ups(db: Session, user: User, now: datetime | None = None) -> dict:
    """Applications whose referral request has waited REMINDER_AFTER_DAYS or more with no recorded answer, longest wait
    first. The same rule as each application's own reminder (dismissals, replies and undone requests included), gathered
    in one place so a request is not missed just because its drawer was never opened. Nothing is scheduled or sent."""
    now = now or _now()
    app_ids = [aid for (aid,) in scoped(db.query(ApplicationReferralEvent.application_id), ApplicationReferralEvent, user)
               .filter(ApplicationReferralEvent.kind == "requested").distinct().limit(500)]
    if not app_ids:
        return {"items": [], "total": 0, "afterDays": REMINDER_AFTER_DAYS}
    by_app: dict[int, list[ApplicationReferralEvent]] = {}
    for row in (scoped(db.query(ApplicationReferralEvent), ApplicationReferralEvent, user)
                .filter(ApplicationReferralEvent.application_id.in_(app_ids))
                .order_by(ApplicationReferralEvent.occurred_at, ApplicationReferralEvent.id)):
        by_app.setdefault(row.application_id, []).append(row)
    owned = {a.id: a for a in scoped(db.query(Application), Application, user).filter(Application.id.in_(app_ids))}
    items = []
    for app_id, rows in by_app.items():
        application = owned.get(app_id)
        if application is None:
            continue
        standing, _ = _view(rows)
        reminder = _reminder(rows, standing, now)
        if reminder:
            items.append({"applicationId": app_id, "company": application.company or "", "position": application.position or "",
                          "daysWaiting": reminder["daysWaiting"], "requestedAt": reminder["requestedAt"]})
    items.sort(key=lambda item: (-item["daysWaiting"], item["applicationId"]))
    return {"items": items[:MAX_FOLLOW_UPS], "total": len(items), "afterDays": REMINDER_AFTER_DAYS}


def history_for_person(db: Session, user: User, person_id: int) -> list[dict]:
    """The standing referral steps the user recorded with this contact, newest first, one line per step with the
    application it was for. Owner-scoped through both the step and the application; corrected or undone steps are left
    out (they stay on the application's own timeline). Read-only."""
    rows = (db.query(ApplicationReferralEvent, Application)
            .join(Application, Application.id == ApplicationReferralEvent.application_id)
            .filter(ApplicationReferralEvent.user_id == user.id, Application.user_id == user.id,
                    ApplicationReferralEvent.person_id == person_id, ApplicationReferralEvent.kind.in_(ACTIONS))
            .order_by(ApplicationReferralEvent.occurred_at.desc(), ApplicationReferralEvent.id.desc()).all())
    if not rows:
        return []
    replaced = {target for (target,) in scoped(db.query(ApplicationReferralEvent.target_id), ApplicationReferralEvent, user)
                .filter(ApplicationReferralEvent.target_id.in_([event.id for event, _ in rows]),
                        ApplicationReferralEvent.kind.notin_(META))}
    return [{"applicationId": application.id, "company": application.company or "", "position": application.position or "",
             "kind": event.kind, "occurredAt": event.occurred_at.isoformat()}
            for event, application in rows if event.id not in replaced][:MAX_HISTORY]


def timeline(db: Session, user: User, application_id: int) -> dict:
    _owned_application(db, user, application_id)
    rows = _events(db, user, application_id)
    standing, replaced = _view(rows)
    shown = [row for row in rows if row.kind not in META]
    people = _people(db, user, {row.person_id for row in shown if row.person_id})
    return {"applicationId": application_id, "events": [_step(row, people, replaced) for row in shown],
            "reminder": _reminder(rows, standing, _now()), "reminderAfterDays": REMINDER_AFTER_DAYS,
            "suggestions": [_suggestion_out(m) for m in _suggested_messages(db, user, application_id, rows, standing)]}


def _suggested_messages(db: Session, user: User, application_id: int, rows: list[ApplicationReferralEvent],
                        standing: list[ApplicationReferralEvent]) -> list[InboundRecruiterMessage]:
    """Incoming mail on this application, received after a standing request, that no step has used or set aside yet."""
    requests = [row.occurred_at for row in standing if row.kind == "requested"]
    if not requests:
        return []
    handled = {row.message_id for row in rows if row.message_id is not None}
    query = (db.query(InboundRecruiterMessage)
             .join(MailboxAccount, InboundRecruiterMessage.mailbox_id == MailboxAccount.id)
             .filter(MailboxAccount.user_id == user.id, InboundRecruiterMessage.application_id == application_id,
                     or_(InboundRecruiterMessage.direction.is_(None), InboundRecruiterMessage.direction != "out"),
                     InboundRecruiterMessage.received_at >= min(requests)))
    if handled:
        query = query.filter(InboundRecruiterMessage.id.notin_(handled))
    return query.order_by(InboundRecruiterMessage.received_at.desc(), InboundRecruiterMessage.id.desc()).limit(MAX_SUGGESTIONS).all()


def _evidence(message: InboundRecruiterMessage) -> str:
    trusted = message.match_method in TRUSTED_LINKS and message.sender_verified is not False
    return "linked" if trusted else "review"


def _suggestion_out(message: InboundRecruiterMessage) -> dict:
    return {"messageId": message.id, "receivedAt": message.received_at.isoformat() if message.received_at else None,
            "from": (message.sender_name or message.sender_email or "")[:120], "subject": (message.subject or "")[:140],
            "evidence": _evidence(message)}


def _same(row: ApplicationReferralEvent, kind: str, person_id, target_id, occurred_at, message_id=None) -> bool:
    return (row.kind == kind and row.person_id == person_id and row.target_id == target_id and row.message_id == message_id
            and (occurred_at is None or row.occurred_at == occurred_at))


def _record(db: Session, user: User, application_id: int, key: str, kind: str, person_id, target_id, occurred_at,
            rows: list[ApplicationReferralEvent], message_id: int | None = None) -> tuple[ApplicationReferralEvent, bool]:
    """Insert one event, or return the one already stored under this key. (event, created)."""
    for row in rows:
        if row.idempotency_key == key:
            if not _same(row, kind, person_id, target_id, occurred_at, message_id):
                raise HTTPException(status_code=409, detail="That key was already used for a different action")
            return row, False
    if len(rows) >= MAX_EVENTS:
        raise HTTPException(status_code=409, detail="This application has reached its limit of referral entries")
    row = ApplicationReferralEvent(user_id=user.id, application_id=application_id, kind=kind, person_id=person_id,
                                   target_id=target_id, message_id=message_id, idempotency_key=key,
                                   occurred_at=occurred_at or _now())
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()                                   # two identical clicks raced: the other one won
        winner = (scoped(db.query(ApplicationReferralEvent), ApplicationReferralEvent, user)
                  .filter_by(application_id=application_id, idempotency_key=key).first())
        if winner is None or not _same(winner, kind, person_id, target_id, occurred_at, message_id):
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
    if action.corrects is not None:
        # Serialize corrections and undo before checking whether the target still stands.
        from src.jobify.network.service import lock_directory

        lock_directory(db, user)
    _owned_application(db, user, application_id)
    rows = _events(db, user, application_id)
    if action.messageId is not None or action.kind == "ignored":
        return _from_suggestion(db, user, application_id, action, rows)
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


def _from_suggestion(db: Session, user: User, application_id: int, action: ReferralAction,
                     rows: list[ApplicationReferralEvent]) -> tuple[dict, bool]:
    """Record "they replied" from a suggested email, or set the email aside. An email can never become "referred"."""
    if action.kind not in ("replied", "ignored") or action.messageId is None:
        raise HTTPException(status_code=422, detail="An email can only be recorded as a reply, or set aside")
    if action.personId is not None or action.corrects is not None or action.occurredAt is not None:
        raise HTTPException(status_code=422, detail="A suggested reply takes only the email")
    replay = next((row for row in rows if row.idempotency_key == action.idempotencyKey), None)
    if replay is None:
        standing, _ = _view(rows)
        offered = {m.id: m for m in _suggested_messages(db, user, application_id, rows, standing)}
        message = offered.get(action.messageId)
        if message is None:
            raise HTTPException(status_code=404, detail="Suggestion not found")
        occurred_at = min(message.received_at or _now(), _now())
    else:
        occurred_at = replay.occurred_at
    _, created = _record(db, user, application_id, action.idempotencyKey, action.kind, None, None, occurred_at, rows,
                           message_id=action.messageId)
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
