"""The Applications board: one card per application, and the contacts on it."""

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (Index("ix_applications_user_created", "user_id", "created_at"),)
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id"))
    
    # Matching
    match_score = Column(Float)
    skills_matched = Column(Text)  # JSON string
    skills_missing = Column(Text)  # JSON string
    
    # Generated content
    resume_version = Column(Text)
    cover_letter = Column(Text)
    
    # Status & Lifecycle
    status = Column(String(50), default="pending")  # saved, ready, applied, interview, offer, negotiation, accepted, rejected
    applied_at = Column(DateTime)

    # Jobify card fields (jobify/src/services/applicationService.js). Manual cards have no
    # job_id, so company/position live here; events/offer are JSON the UI replaces wholesale.
    company = Column(String(500), nullable=True)
    position = Column(String(500), nullable=True)
    notes = Column(Text, nullable=True)
    source = Column(String(50), nullable=True)  # manual | job | email
    events_json = Column(Text, nullable=True)   # [{id, title, at}]
    offer_json = Column(Text, nullable=True)    # {salary, deadline} or null

    # Kanban Board & Priority Positioning
    kanban_stage = Column(String(50), default="applied", index=True)
    kanban_order = Column(Integer, default=0)

    # Next Action & Countdown Timers (Amber, Blue, Red alerts)
    next_action_type = Column(String(50), nullable=True)
    next_action_title = Column(String(255), nullable=True)
    next_action_due_at = Column(DateTime, nullable=True)

    # Recruiter Email Thread Provenance
    recruiter_name = Column(String(255), nullable=True)
    recruiter_email = Column(String(255), nullable=True)
    recruiter_company = Column(String(255), nullable=True)
    email_subject = Column(String(500), nullable=True)
    email_thread_id = Column(String(255), nullable=True)
    last_email_received_at = Column(DateTime, nullable=True)

    # Submission packet & proof
    ats_detected = Column(String(100))
    customized_resume_path = Column(Text)
    cover_letter_path = Column(Text)
    submission_notes = Column(Text)
    proof_url = Column(Text)
    proof_notes = Column(Text)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    job = relationship("Job", back_populates="applications")
    user = relationship("User", back_populates="applications")


class Contact(Base):
    __tablename__ = "contacts"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    name = Column(String(255), nullable=False)
    title = Column(String(255))
    email = Column(String(255))
    linkedin_url = Column(Text)
    twitter_url = Column(Text, nullable=True)
    company = Column(String(255), nullable=False)
    department = Column(String(255))
    confidence_score = Column(Integer, default=0)
    
    # Source tracking
    source = Column(String(100))  # 'linkedin', 'website', 'generated', 'startups_gallery'
    found_at = Column(DateTime, default=datetime.utcnow)
    
    # Unsubscribe / Do-not-contact tracking (Requirement 17.4)
    do_not_contact = Column(Boolean, default=False)  # True when contact requests unsubscribe
    do_not_contact_reason = Column(String(255))  # e.g., 'unsubscribe_reply', 'bounced'
    do_not_contact_at = Column(DateTime)  # When the do-not-contact flag was set
    
    # Relationships
    user = relationship("User", back_populates="contacts")
    outreach_records = relationship("OutreachRecord", back_populates="contact")
