"""Email: the read-only Gmail connection, the send-from-my-Gmail connection and sends, and inbound recruiter mail."""

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base


class MailboxAccount(Base):
    """Connected user mailbox (Gmail / Outlook) for incoming recruiter message synchronization."""
    __tablename__ = "mailbox_accounts"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    provider = Column(String(50), default="gmail")  # gmail, outlook, custom
    email_address = Column(String(255), nullable=False, unique=True, index=True)
    imap_host = Column(String(255), default="imap.gmail.com")
    imap_port = Column(Integer, default=993)
    use_ssl = Column(Boolean, default=True)
    is_connected = Column(Boolean, default=True)
    auto_advance_pipeline = Column(Boolean, default=True)
    last_sync_at = Column(DateTime, nullable=True)
    total_messages_scanned = Column(Integer, default=0)
    total_advancements = Column(Integer, default=0)
    # Jobify Gmail OAuth (read-only). Refresh token is Fernet-encrypted; never returned by the API.
    oauth_refresh_token_enc = Column(Text, nullable=True)
    sync_status = Column(String(30), nullable=True)  # connected | syncing | failed | disconnected
    last_error = Column(Text, nullable=True)
    next_scan_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    messages = relationship("InboundRecruiterMessage", back_populates="mailbox", cascade="all, delete-orphan")


class GmailSendAccount(Base):
    """A user's Gmail connected for *sending only* (gmail.send, a sensitive scope: no mailbox read access).

    Kept apart from MailboxAccount on purpose: asking for gmail.send together with gmail.readonly would put the
    whole app in Google's restricted tier. The refresh token is Fernet-encrypted and never returned by the API."""
    __tablename__ = "gmail_send_accounts"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True, index=True)
    email_address = Column(String(255), nullable=False)
    oauth_refresh_token_enc = Column(Text, nullable=True)
    status = Column(String(30), default="connected")  # connected | needs_reconnect | disconnected
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class OutreachSend(Base):
    """One email the user explicitly sent from their own Gmail (audit trail + daily cap)."""
    __tablename__ = "outreach_sends"
    __table_args__ = (Index("ix_outreach_sends_user_sent", "user_id", "sent_at"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    application_id = Column(Integer, ForeignKey("applications.id"), nullable=True)
    to_email = Column(String(255), nullable=False)
    subject = Column(String(500), nullable=False)
    gmail_message_id = Column(String(255), nullable=True)
    gmail_thread_id = Column(String(255), nullable=True)
    rfc_message_id = Column(String(255), nullable=True)
    sent_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class InboundRecruiterMessage(Base):
    """Audit log of incoming recruiter messages classified and auto-advanced through the pipeline."""
    __tablename__ = "inbound_recruiter_messages"
    __table_args__ = (
        Index("ix_inbound_mailbox_message_id", "mailbox_id", "message_id"),  # dedupe on ingest
        Index("ix_inbound_mailbox_received", "mailbox_id", "received_at"),   # inbox list
    )

    id = Column(Integer, primary_key=True)
    mailbox_id = Column(Integer, ForeignKey("mailbox_accounts.id"), nullable=True, index=True)
    application_id = Column(Integer, ForeignKey("applications.id"), nullable=True, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=True, index=True)
    
    sender_email = Column(String(255), nullable=False, index=True)
    sender_name = Column(String(255), nullable=True)
    recipient_email = Column(String(255), nullable=True)
    subject = Column(String(500), nullable=False)
    snippet = Column(Text, nullable=True)
    body_text = Column(Text, nullable=True)
    
    # Classification & Auto-Advancement
    classified_intent = Column(String(50), nullable=False)  # INTERVIEW_INVITATION, ASSESSMENT, OFFER, REJECTION, FOLLOW_UP_REQUIRED
    confidence_score = Column(Float, default=0.90)
    previous_kanban_stage = Column(String(50), nullable=True)
    new_kanban_stage = Column(String(50), nullable=True)
    auto_advanced = Column(Boolean, default=True)
    
    # Jobify inbox: direction in|out, read state, threading, sender authentication (SPF/DKIM/DMARC).
    direction = Column(String(10), default="in", nullable=True)
    is_read = Column(Boolean, default=False, nullable=True)
    in_reply_to = Column(String(500), nullable=True)
    sender_verified = Column(Boolean, nullable=True)
    match_method = Column(String(16), nullable=True)   # tag | thread | guess | NULL (unmatched, or stored before this column)
    message_id = Column(String(255), nullable=True)
    thread_id = Column(String(255), nullable=True)
    received_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    mailbox = relationship("MailboxAccount", back_populates="messages")
    application = relationship("Application")
    job = relationship("Job")
