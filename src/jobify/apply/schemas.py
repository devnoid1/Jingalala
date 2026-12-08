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


class _JobOrLink(ApplyInput):
    """A job from the catalog (``jobId``) or a pasted posting link (``url``): exactly one of them."""

    jobId: int | None = Field(default=None, ge=1)
    url: str | None = Field(default=None, min_length=4, max_length=2000)

    @model_validator(mode="after")
    def _one(self):
        if (self.jobId is None) == (self.url is None):
            raise ValueError("Send either jobId or url.")
        return self


class DraftCreate(_JobOrLink):
    pass


class LinkCheck(ApplyInput):
    url: str = Field(min_length=1, max_length=2000)


class FieldValue(ApplyInput):
    index: int = Field(ge=0, le=500)
    value: str | None = Field(default=None, max_length=4000)


class DraftFieldsInput(ApplyInput):
    revision: int = Field(ge=0)
    values: list[FieldValue] = Field(min_length=1, max_length=200)


class DraftResumeInput(ApplyInput):
    revision: int = Field(ge=0)
    choice: Literal["tailored", "profile"]


class DraftApproveInput(ApplyInput):
    revision: int = Field(ge=0)


class DraftSubmitInput(ApplyInput):
    revision: int = Field(ge=0)
    confirm: bool = Field(strict=True)


MAX_PREVIEW_SELECTION = 3
MAX_BATCH_SIZE = 10


class SavedPreviewsInput(ApplyInput):
    jobIds: list[Annotated[int, Field(ge=1, strict=True)]] = Field(min_length=1, max_length=MAX_PREVIEW_SELECTION)

    @model_validator(mode="after")
    def unique_jobs(self):
        if len(set(self.jobIds)) != len(self.jobIds):
            raise ValueError("Include each saved job once.")
        return self


class BatchDraftInput(ApplyInput):
    draftId: int = Field(ge=1)
    revision: int = Field(ge=0)


class DraftBatchSubmitInput(ApplyInput):
    items: list[BatchDraftInput] = Field(min_length=1, max_length=MAX_BATCH_SIZE)
    expectedCredits: int = Field(ge=0, strict=True)
    confirm: bool = Field(strict=True)

    @model_validator(mode="after")
    def unique_drafts(self):
        if len({item.draftId for item in self.items}) != len(self.items):
            raise ValueError("Include each draft once.")
        return self


class WorkdayStart(_JobOrLink):
    confirm: bool = Field(strict=True)
