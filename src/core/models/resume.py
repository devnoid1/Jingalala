"""Resume studio: the structured resume profile, tailored resumes, ATS reviews and the paid AI runs."""

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base


class ResumeProfile(Base):
    """A user's structured profile for resume writing (Jobify). `data` is a Profile JSON document
    (src/jobify/services/tailoring/profile.py): the only source of facts for tailored resumes."""
    __tablename__ = "resume_profiles"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    data = Column(Text, nullable=False, default="{}")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class TailoredResume(Base):
    """The resume written for one job (one per user and job): what the posting asked for, how the profile
    matches, and the editable units. `history` holds earlier unit snapshots for undo."""
    __tablename__ = "tailored_resumes"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_tailored_resumes_user_job"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    extracted = Column(Text, nullable=False, default="{}")
    match = Column(Text, nullable=True)
    units = Column(Text, nullable=False, default="[]")
    history = Column(Text, nullable=False, default="[]")
    last_reply = Column(String(600), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ResumeReview(Base):
    """ATS pointers for one user's resume against one job (src/jobify/services/tailoring/ats_review.py). `result` is
    the review JSON; each pointer carries the user's verdict (open / applied / dismissed), which is how suggestion
    quality is measured."""
    __tablename__ = "resume_reviews"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_resume_reviews_user_job"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    result = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ResumeTask(Base):
    """One paid AI run: kind = import | tailor | refine. Charged up front, refunded on failure or when it
    produced nothing (credits_refunded). status: queued -> running -> done | failed."""
    __tablename__ = "resume_tasks"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    kind = Column(String(16), nullable=False)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=True, index=True)
    status = Column(String(16), nullable=False, default="queued")
    payload = Column(Text, nullable=True)           # JSON input (resume text, refine request)
    reply = Column(String(600), nullable=True)      # refine: what the model said
    error = Column(String(300), nullable=True)
    credits_charged = Column(Integer, nullable=False, default=0)
    credits_refunded = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)


class Resume(Base):
    __tablename__ = "resumes"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    original_content = Column(Text, nullable=False)
    skills = Column(Text)  # JSON string
    experience_years = Column(Float)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)

    user = relationship("User", back_populates="resumes")
