"""Validated inputs shared by the application settings endpoints."""

from datetime import date
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from src.core.application_questions import normalize_question

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
ConsentKind = Literal["auto_apply", "portal_accounts", "eeo"]


class ApplyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProfileInput(ApplyInput):
    phone: ShortText | None = None
    address: ShortText | None = None
    work_auth: ShortText | None = None
    sponsorship: bool | None = None
    notice_days: int | None = Field(default=None, ge=0, le=365)
    salary: ShortText | None = None
    relocate: bool | None = None
    start_date: date | None = None


class EeoInput(ApplyInput):
    gender: ShortText = "Prefer not to say"
    race_ethnicity: ShortText = "Prefer not to say"
    veteran_status: ShortText = "Prefer not to say"
    disability_status: ShortText = "Prefer not to say"


class SettingsInput(ApplyInput):
    mode: Literal["review", "swipe_approves", "batch"] = "review"
    min_match: int = Field(default=65, ge=50, le=100)
    daily_cap: int = Field(default=25, ge=1, le=100)
    cooldown_days: int = Field(default=90, ge=0, le=365)
    blocklist: list[ShortText] = Field(default_factory=list, max_length=200)
    quiet_start_hour: int | None = Field(default=None, ge=0, le=23)
    quiet_end_hour: int | None = Field(default=None, ge=0, le=23)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Use an IANA timezone such as Asia/Kolkata") from exc
        return value

    @model_validator(mode="after")
    def quiet_hours(self):
        if (self.quiet_start_hour is None) != (self.quiet_end_hour is None):
            raise ValueError("Set both quiet-hours endpoints or leave both empty")
        if self.quiet_start_hour is not None and self.quiet_start_hour == self.quiet_end_hour:
            raise ValueError("Quiet hours must have different start and end hours")
        return self


class ConsentInput(ApplyInput):
    granted: bool = Field(strict=True)
    version: Literal["1"]


class AnswerInput(ApplyInput):
    question: Question
    answer: Answer
    approved: bool

    @field_validator("question")
    @classmethod
    def valid_question(cls, value: str) -> str:
        key = normalize_question(value)
        if not key:
            raise ValueError("Enter a question containing letters or numbers")
        if len(key) > 500:
            raise ValueError("Use a shorter question")
        if "\x00" in value:
            raise ValueError("Remove NUL characters from the question")
        return value

    @field_validator("answer")
    @classmethod
    def valid_answer(cls, value: str) -> str:
        if "\x00" in value:
            raise ValueError("Remove NUL characters from the answer")
        return value


class ReviewFields(ProfileInput):
    name: ShortText | None = None
    email: ShortText | None = None


class ReviewApproval(ApplyInput):
    revision: Annotated[str, StringConstraints(min_length=36, max_length=36)]


class ReviewEdit(ReviewApproval):
    fields: ReviewFields


class SubmissionApproval(ReviewApproval):
    credit_cost: int = Field(alias="creditCost", strict=True, ge=0)
    values: dict[
        Annotated[str, StringConstraints(max_length=32)],
        Annotated[str, StringConstraints(max_length=40_000)] |
        Annotated[list[Annotated[str, StringConstraints(max_length=100)]], Field(max_length=100)],
    ] = Field(max_length=100)


class CompleteApplyTask(ApplyInput):
    basis: Annotated[str, StringConstraints(min_length=36, max_length=64)]
