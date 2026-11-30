"""Candidate-owned application form data, preferences, and versioned consent."""

from datetime import datetime

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, SmallInteger, String, Text, UniqueConstraint,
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


class AnsweredQuestion(Base):
    """
    A canonical (question -> answer) pair the system has produced or been
    given before. Keyed by a normalized version of the question text so
    that near-duplicate phrasings ("Do you require visa sponsorship?" vs
    "Will you now or in the future require sponsorship?") can still hit
    the cache via fuzzy matching in the service layer.
    """
    __tablename__ = "answered_questions"

    __table_args__ = (Index("ix_answered_questions_user", "user_id", "normalized_question", unique=True),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", name="fk_answered_questions_user_id", ondelete="CASCADE"))

    # Original question text, as encountered (e.g. from an ATS form field
    # label, or a recurring objection raised in an email reply).
    question_text = Column(Text, nullable=False)

    # Normalized form used for exact/fuzzy lookups (lowercased, punctuation
    # stripped, whitespace collapsed). Indexed for fast lookup.
    normalized_question = Column(String(500), nullable=False, index=True)

    # The answer to reuse verbatim next time this question is seen.
    answer_text = Column(Text, nullable=False)

    # Where the answer came from: "ai_generated", "user_provided", "edited"
    source = Column(String(50), default="ai_generated")

    # Optional context tags, e.g. "visa_sponsorship", "salary_expectation",
    # "notice_period" — lets you group/report on question categories.
    category = Column(String(100), nullable=True)

    # Which context this was answered in: "ats_application", "email_reply",
    # "outreach_followup". Useful since job-finder spans multiple channels.
    context = Column(String(50), default="ats_application")

    # Has a human reviewed/approved this answer? AI-generated answers
    # should probably be reviewed before being auto-reused at scale.
    approved = Column(Boolean, default=False)

    # How many times this cached answer has been reused.
    times_used = Column(Integer, default=0)

    # Confidence score from the matcher when this was retrieved via fuzzy
    # match rather than an exact hit (1.0 = exact match).
    match_confidence = Column(Float, default=1.0)

    created_at = Column(DateTime, default=datetime.utcnow)
    last_used_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "question_text": self.question_text,
            "normalized_question": self.normalized_question,
            "answer_text": self.answer_text,
            "source": self.source,
            "category": self.category,
            "context": self.context,
            "approved": self.approved,
            "times_used": self.times_used,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_used_at": self.last_used_at.isoformat() if self.last_used_at else None,
        }
