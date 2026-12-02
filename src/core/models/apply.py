"""Candidate-owned application form data, preferences, and versioned consent."""

from datetime import datetime

from sqlalchemy import (
    Boolean, Column, DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text, UniqueConstraint,
)

from .base import Base


class ApplyProfile(Base):
    __tablename__ = "apply_profiles"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    data = Column(Text, nullable=False, default="{}")
    eeo_encrypted = Column(Text)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class ApplySettings(Base):
    __tablename__ = "apply_settings"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    mode = Column(String(16), nullable=False, default="review")
    min_match = Column(SmallInteger, nullable=False, default=65)
    daily_cap = Column(SmallInteger, nullable=False, default=25)
    cooldown_days = Column(SmallInteger, nullable=False, default=90)
    blocklist = Column(Text, nullable=False, default="[]")
    quiet_start_hour = Column(SmallInteger)
    quiet_end_hour = Column(SmallInteger)
    timezone = Column(String(64), nullable=False, default="Asia/Kolkata")


class ApplyConsent(Base):
    __tablename__ = "apply_consents"
    __table_args__ = (UniqueConstraint("user_id", "kind", "version", name="uq_apply_consents"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind = Column(String(32), nullable=False)
    version = Column(String(16), nullable=False)
    granted_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    revoked_at = Column(DateTime)


class ApplyAnswer(Base):
    """A candidate's answer to a reusable application question."""

    __tablename__ = "apply_answers"
    __table_args__ = (UniqueConstraint("user_id", "normalized_question", name="uq_apply_answers_question"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    question_text = Column(Text, nullable=False)
    normalized_question = Column(String(500), nullable=False)
    answer_text = Column(Text, nullable=False)
    approved = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "question_text": self.question_text,
            "normalized_question": self.normalized_question,
            "answer_text": self.answer_text,
            "source": "user_provided",
            "category": None,
            "context": "ats_application",
            "approved": self.approved,
            "times_used": 0,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_used_at": None,
        }


class ApplyReview(Base):
    """The candidate's review of draft application details for one catalog listing."""

    __tablename__ = "apply_reviews"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_apply_reviews_user_job"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    posting_url = Column(Text, nullable=False)
    company = Column(String(500), nullable=False)
    title = Column(String(500), nullable=False)
    revision = Column(String(36), nullable=False)
    fields = Column(Text, nullable=False)
    consent_at = Column(DateTime, nullable=False)
    reviewed_at = Column(DateTime)
    expires_at = Column(DateTime, nullable=False)


class ApplyRun(Base):
    """An employer form preview, its confirmed payload, and provider receipt."""

    __tablename__ = "apply_runs"
    __table_args__ = (
        UniqueConstraint("user_id", "job_id", name="uq_apply_runs_user_job"),
        UniqueConstraint("user_id", "board", "posting_id", name="uq_apply_runs_user_posting"),
        Index("ix_apply_runs_state_attempt", "state", "submit_attempted_at"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    application_id = Column(Integer, ForeignKey("applications.id", ondelete="SET NULL"))
    board = Column(String(100), nullable=False)
    posting_id = Column(String(18), nullable=False)
    draft_revision = Column(String(36), nullable=False)
    preview_revision = Column(String(36), nullable=False)
    form = Column(Text, nullable=False)
    values = Column(Text, nullable=False)
    consent_at = Column(DateTime, nullable=False)
    state = Column(String(16), nullable=False)
    reason = Column(String(255))
    receipt = Column(Text)
    credits_charged = Column(Integer, nullable=False, default=0)
    credits_refunded = Column(Boolean, nullable=False, default=False)
    approved_at = Column(DateTime)
    submit_attempted_at = Column(DateTime)
    expires_at = Column(DateTime, nullable=False)


class ApplyTask(Base):
    """Candidate action needed to continue or reconcile an employer form."""

    __tablename__ = "apply_tasks"
    __table_args__ = (
        UniqueConstraint("run_id", "kind", name="uq_apply_tasks_run_kind"),
        Index("ix_apply_tasks_user_open", "user_id", "completed_at", "expires_at"),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    run_id = Column(Integer, ForeignKey("apply_runs.id", ondelete="CASCADE"), nullable=False)
    kind = Column(String(24), nullable=False)
    basis = Column(String(64), nullable=False)
    details = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    completed_at = Column(DateTime)
