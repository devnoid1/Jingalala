"""Persist application profile, preferences and explicit versioned consent."""

import json
from datetime import datetime

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import false, update
from sqlalchemy.orm import Session

from src.api.contract import iso_utc, scoped
from src.core.application_questions import normalize_question
from src.core.config import settings
from src.core.models import User
from src.core.models.apply import ApplyAnswer, ApplyConsent, ApplyProfile, ApplySettings
from src.jobify.jobs.logos import company_key

from . import accounts
from .schemas import AnswerInput, ConsentInput, ConsentKind, EeoInput, ProfileInput, SettingsInput

CONSENT_TEXT = {
    "auto_apply": "Jingalala may submit applications for jobs you select using your profile, résumé and saved answers.",
    "portal_accounts": "Jingalala may create employer portal accounts for applications you approve.",
    "eeo": "Jingalala may use the optional demographic answers you explicitly provide for applications you approve.",
}
CONSENT_VERSION = "1"


def lock_user(db: Session, user: User) -> None:
    # Serialize this user's writes, including the first upsert and concurrent account deletion.
    if db.get_bind().dialect.name == "sqlite":
        # SQLite ignores FOR UPDATE. Acquire its write lock before reading any apply rows.
        db.execute(update(User.__table__).where(false()).values(id=User.id))
    if db.query(User.id).filter(User.id == user.id).with_for_update().scalar() is None:
        raise HTTPException(401, "Account is unavailable")


def get_profile(db: Session, user: User) -> ProfileInput:
    row = scoped(db.query(ApplyProfile), ApplyProfile, user).one_or_none()
    return ProfileInput.model_validate_json(row.data) if row else ProfileInput()


def save_profile(db: Session, user: User, payload: ProfileInput) -> ProfileInput:
    lock_user(db, user)
    row = scoped(db.query(ApplyProfile), ApplyProfile, user).one_or_none()
    if row is None:
        row = ApplyProfile(user_id=user.id)
        db.add(row)
    elif row.data:
        # Older clients only know the original fields. Explicit null still clears an answer.
        current = ProfileInput.model_validate_json(row.data).model_dump()
        try:
            payload = ProfileInput.model_validate({**current, **payload.model_dump(exclude_unset=True)})
        except ValidationError as exc:
            raise HTTPException(422, "Check your profile fields and education dates.") from exc
    row.data = payload.model_dump_json()
    db.commit()
    return payload


def _eeo_cipher() -> Fernet:
    try:
        return Fernet((settings.token_encryption_key or "").encode())
    except ValueError as exc:
        raise HTTPException(503, "Demographic answer storage is unavailable") from exc


def get_eeo(db: Session, user: User) -> EeoInput:
    # Read the ciphertext and active consent in one database snapshot.
    ciphertext = scoped(db.query(ApplyProfile.eeo_encrypted), ApplyProfile, user).filter(
        _active_consent(db, user, "eeo").exists(),
    ).scalar()
    if ciphertext is None:
        return EeoInput()
    try:
        return EeoInput.model_validate_json(_eeo_cipher().decrypt(ciphertext.encode()))
    except (InvalidToken, ValidationError):
        raise HTTPException(503, "Demographic answer storage is unavailable") from None


def save_eeo(db: Session, user: User, payload: EeoInput) -> EeoInput:
    lock_user(db, user)
    if not has_consent(db, user, "eeo"):
        raise HTTPException(409, {"code": "CONSENT_REQUIRED", "message": "Grant consent before saving demographic answers"})
    encrypted = _eeo_cipher().encrypt(payload.model_dump_json().encode()).decode()
    row = scoped(db.query(ApplyProfile), ApplyProfile, user).one_or_none()
    if row is None:
        row = ApplyProfile(user_id=user.id)
        db.add(row)
    row.eeo_encrypted = encrypted
    db.commit()
    return payload


def get_settings(db: Session, user: User) -> SettingsInput:
    row = scoped(db.query(ApplySettings), ApplySettings, user).one_or_none()
    if row is None:
        return SettingsInput()
    values = {name: getattr(row, name) for name in SettingsInput.model_fields}
    values["blocklist"] = json.loads(row.blocklist)
    return SettingsInput.model_validate(values)


def save_settings(db: Session, user: User, payload: SettingsInput) -> SettingsInput:
    lock_user(db, user)
    row = scoped(db.query(ApplySettings), ApplySettings, user).one_or_none()
    if row is None:
        row = ApplySettings(user_id=user.id)
        db.add(row)
    data = payload.model_dump()
    data["blocklist"] = json.dumps(sorted({key for item in payload.blocklist if (key := company_key(item))}))
    for name, value in data.items():
        setattr(row, name, value)
    db.commit()
    return get_settings(db, user)


def consents(db: Session, user: User) -> list[dict]:
    rows = {
        row.kind: row for row in scoped(db.query(ApplyConsent), ApplyConsent, user)
        .filter_by(version=CONSENT_VERSION)
    }
    return [
        {
            "kind": kind, "version": CONSENT_VERSION, "text": text,
            "grantedAt": iso_utc(rows[kind].granted_at) if kind in rows and rows[kind].revoked_at is None else None,
        }
        for kind, text in CONSENT_TEXT.items()
    ]


def _active_consent(db: Session, user: User, kind: ConsentKind):
    return scoped(db.query(ApplyConsent.id), ApplyConsent, user).filter_by(
        kind=kind, version=CONSENT_VERSION, revoked_at=None,
    )


def has_consent(db: Session, user: User, kind: ConsentKind) -> bool:
    return _active_consent(db, user, kind).scalar() is not None


def save_consent(db: Session, user: User, kind: ConsentKind, payload: ConsentInput) -> dict:
    lock_user(db, user)
    row = scoped(db.query(ApplyConsent), ApplyConsent, user).filter_by(kind=kind, version=payload.version).one_or_none()
    now = datetime.utcnow()
    if payload.granted:
        if row is None:
            row = ApplyConsent(user_id=user.id, kind=kind, version=payload.version, granted_at=now)
            db.add(row)
        elif row.revoked_at is not None:
            row.granted_at = now
            row.revoked_at = None
    else:
        if row is not None and row.revoked_at is None:
            row.revoked_at = now
        if kind == "eeo":
            scoped(db.query(ApplyProfile), ApplyProfile, user).update({ApplyProfile.eeo_encrypted: None})
        if kind == "portal_accounts":                        # forget every stored employer login
            accounts.forget_all(db, user)
    db.commit()
    return next(item for item in consents(db, user) if item["kind"] == kind)


def answer_query(db: Session, user: User):
    return scoped(db.query(ApplyAnswer), ApplyAnswer, user).order_by(ApplyAnswer.id.desc())


def save_answer(db: Session, user: User, payload: AnswerInput) -> dict:
    lock_user(db, user)
    key = normalize_question(payload.question)
    row = answer_query(db, user).filter_by(normalized_question=key).one_or_none()
    if row is None:
        row = ApplyAnswer(user_id=user.id, normalized_question=key)
        db.add(row)
    row.question_text = payload.question
    row.answer_text = payload.answer
    row.approved = payload.approved
    db.commit()
    return row.to_dict()
