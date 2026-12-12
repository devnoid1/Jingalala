"""Candidate-owned application form data, preferences, and versioned consent."""

from datetime import datetime

from sqlalchemy import (
    Boolean, Column, DateTime, ForeignKey, Index, Integer, LargeBinary, SmallInteger, String, Text, UniqueConstraint,
)

from sqlalchemy.orm import deferred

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


class ApplyDraft(Base):
    """One employer application form, read and filled for the candidate to review before anything is sent.

    ``fields`` is the JSON list of what the form asks and the value chosen for each (``forms.fields.FieldResult``
    plus the candidate's edits). ``signature`` fingerprints the form's questions: a submission re-reads the form
    and stops if it changed. Approval is bound to ``approved_revision`` and expires at ``expires_at``.
    """

    __tablename__ = "apply_drafts"
    __table_args__ = (Index("ix_apply_drafts_handoff", "status", "updated_at"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="SET NULL"), index=True)
    url = Column(Text, nullable=False)
    portal = Column(String(32), nullable=False)
    company = Column(String(255))           # from the catalog job, else the posting URL (a pasted link)
    title = Column(String(255))
    resume_bytes = deferred(Column(LargeBinary))
    resume_sha256 = Column(String(64))
    resume_kind = Column(String(16))
    requested_at = Column(DateTime)  # Student selected Apply for this posting. NULL preserves preview-only drafts.
    attempted_at = Column(DateTime)
    reader_claims = Column(Integer, nullable=False, default=0, server_default="0")
    notice_pending = Column(Boolean, nullable=False, default=False, server_default="0")
    resume_choice = Column(String(16))      # None/"tailored": the resume made for this job when there is one; "profile": the original
    status = Column(String(16), nullable=False, default="reading")
    fields = Column(Text, nullable=False, default="[]")
    signature = Column(String(64))
    revision = Column(Integer, nullable=False, default=0)
    approved_revision = Column(Integer)
    approved_at = Column(DateTime)
    expires_at = Column(DateTime)
    submitted_at = Column(DateTime)
    receipt = Column(Text)
    error = Column(Text)
    credits_charged = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class PortalAccount(Base):
    """An employer-portal login Jingalala created for the candidate (Workday: one per employer tenant).

    The login is the candidate's Jingalala inbox address, so the portal's verification and status emails
    land in their inbox. The password is generated, Fernet-encrypted with ``TOKEN_ENCRYPTION_KEY`` and
    never logged; revoking the ``portal_accounts`` consent deletes these rows.
    """

    __tablename__ = "apply_portal_accounts"
    __table_args__ = (UniqueConstraint("user_id", "portal", "site", name="uq_apply_portal_accounts_site"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    portal = Column(String(32), nullable=False)
    site = Column(String(255), nullable=False)
    login_email = Column(String(255), nullable=False)
    password_encrypted = Column(Text, nullable=False)
    status = Column(String(16), nullable=False, default="new")        # new | created | verified
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    verified_at = Column(DateTime)
    last_used_at = Column(DateTime)


class ApplyProof(Base):
    """What the candidate can show for one sent application: the final page as Jingalala saw it.

    ``image`` is a small JPEG of the visible confirmation page (capped in size), ``page_text`` the first
    part of its text. Kept with the draft and deleted with it or with the account.
    """

    __tablename__ = "apply_proofs"

    id = Column(Integer, primary_key=True)
    draft_id = Column(Integer, ForeignKey("apply_drafts.id", ondelete="CASCADE"), nullable=False, unique=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    image = Column(LargeBinary)
    page_text = Column(Text)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class PortalRequest(Base):
    """A pasted job link whose portal Jingalala can't fill yet. Only the host is kept (no path, no query),
    so the owner can see which portals people need most."""

    __tablename__ = "apply_portal_requests"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    host = Column(String(255), nullable=False, index=True)
    portal = Column(String(32))
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
