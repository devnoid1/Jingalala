"""The welcome flow's answers: a few validated choices about the user's search.

Used to (1) pre-fill the matching profile (target roles, locations), (2) tell the user what Jobify will do next,
and (3) show us, in aggregate, what job seekers need. Every choice comes from a fixed list (free text is length-
capped), nothing is inferred, and nothing here is sent anywhere. Saved step by step so leaving halfway loses nothing.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from src.models import ResumeTask, User, UserOnboarding

Stage = Literal["explore", "active", "urgent", "employed"]
Level = Literal["student", "junior", "mid", "senior", "lead", "exec"]
WorkMode = Literal["remote", "hybrid", "onsite"]
Priority = Literal["salary", "growth", "learning", "balance", "mission", "stability", "remote", "title"]
Blocker = Literal["replies", "tailoring", "fit", "interviews", "negotiation", "time"]
Hours = Literal["lt1", "1to3", "3to7", "7plus"]
Heard = Literal["search", "friend", "linkedin", "x", "reddit", "youtube", "other"]


def _texts(values: list[str], limit: int, size: int) -> list[str]:
    out: list[str] = []
    for v in values:
        t = " ".join(str(v).split())[:size]
        if t and t.casefold() not in {x.casefold() for x in out}:
            out.append(t)
    return out[:limit]


class Answers(BaseModel):
    stage: Stage | None = None
    level: Level | None = None
    roles: list[str] = Field(default_factory=list, max_length=20)
    workModes: list[WorkMode] = Field(default_factory=list, max_length=3)
    locations: list[str] = Field(default_factory=list, max_length=20)
    priorities: list[Priority] = Field(default_factory=list, max_length=8)
    blockers: list[Blocker] = Field(default_factory=list, max_length=6)
    hoursPerWeek: Hours | None = None
    heardFrom: Heard | None = None

    @field_validator("roles")
    @classmethod
    def _roles(cls, v: list[str]) -> list[str]:
        return _texts(v, 5, 60)

    @field_validator("locations")
    @classmethod
    def _locations(cls, v: list[str]) -> list[str]:
        return _texts(v, 5, 60)

    @field_validator("priorities")
    @classmethod
    def _priorities(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))[:3]          # "pick up to three": keep the first three, in order

    @field_validator("blockers", "workModes")
    @classmethod
    def _unique(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


def _row(db: Session, user: User) -> UserOnboarding | None:
    return db.query(UserOnboarding).filter_by(user_id=user.id).first()


def free_import_available(db: Session, user: User) -> bool:
    """The first successful AI resume read is free (welcome gift); later ones cost credits."""
    return db.query(ResumeTask).filter_by(user_id=user.id, kind="import", status="done").first() is None


def get(db: Session, user: User) -> dict:
    row = _row(db, user)
    try:
        answers = Answers.model_validate(json.loads(row.answers)) if row else Answers()
    except (ValueError, TypeError):
        answers = Answers()
    return {"answers": answers.model_dump(), "completed": bool(row and row.completed_at), "freeImport": free_import_available(db, user)}


def save(db: Session, user: User, answers: Answers, completed: bool = False) -> dict:
    row = _row(db, user)
    raw = answers.model_dump_json()
    if row is None:
        row = UserOnboarding(user_id=user.id, answers=raw)
        db.add(row)
    else:
        row.answers = raw
    if completed and row.completed_at is None:
        row.completed_at = datetime.utcnow()
    db.commit()
    return get(db, user)
