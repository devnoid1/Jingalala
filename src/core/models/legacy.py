"""Tables used only by the legacy platform (outreach pipeline, metrics, X/Telegram integrations). Customers never reach these; they stay registered so Alembic and account deletion see every table."""

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base


class OutreachRecord(Base):
    __tablename__ = "outreach_records"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    contact_id = Column(Integer, ForeignKey("contacts.id"))
    job_id = Column(Integer, ForeignKey("jobs.id"))
    
    # Email details
    subject = Column(String(500))
    body = Column(Text)
    template_type = Column(String(100))  # 'hr_outreach', 'engineering_manager', 'follow_up'
    
    # Status tracking
    status = Column(String(50), default="sent")  # sent, bounced, replied, no_response
    sent_at = Column(DateTime, default=datetime.utcnow)
    replied_at = Column(DateTime)
    email_sent = Column(Boolean, default=False)
    contact_email = Column(String(255))
    contact_name = Column(String(255))
    
    # Follow-up tracking
    follow_up_scheduled = Column(DateTime)
    follow_up_sent = Column(Boolean, default=False)
    follow_up_count = Column(Integer, default=0)
    last_follow_up_at = Column(DateTime)

    # Outreach intelligence (Task 6)
    reply_sentiment = Column(String(20))        # positive|negative|neutral|unsubscribe|referral
    ab_variant = Column(Integer, default=0)     # which A/B subject variant was used
    send_scheduled_at = Column(DateTime)        # SmartTimer scheduled send time
    timezone_detected = Column(String(100))     # detected recipient timezone
    
    # Relationships
    user = relationship("User", back_populates="outreach_records")
    contact = relationship("Contact", back_populates="outreach_records")
    job = relationship("Job")


class ProcessingResult(Base):
    """Results from async pipeline job processing (Requirement 21.6)."""
    __tablename__ = "processing_results"
    
    id = Column(Integer, primary_key=True)
    job_id = Column(String(255), nullable=False)
    
    # Processing status
    status = Column(String(50), nullable=False)  # pending, processing, completed, failed, retrying
    
    # Result data
    data = Column(Text)  # JSON string with processing result data
    error = Column(Text)  # Error message if failed
    error_type = Column(String(100))  # Error type/category
    
    # Metrics
    attempt_count = Column(Integer, default=1)
    processing_time_ms = Column(Float, default=0.0)
    worker_id = Column(String(100))
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PipelineMetric(Base):
    """Performance metrics for async pipeline execution (Requirement 21.7)."""
    __tablename__ = "pipeline_metrics"
    
    id = Column(Integer, primary_key=True)
    
    # Job metrics
    jobs_queued = Column(Integer, default=0)
    jobs_completed = Column(Integer, default=0)
    jobs_failed = Column(Integer, default=0)
    
    # Queue metrics
    queue_size = Column(Integer, default=0)
    queue_backpressure_events = Column(Integer, default=0)
    queue_wait_time_ms = Column(Float, default=0.0)
    
    # Worker metrics
    workers_active = Column(Integer, default=0)
    workers_total = Column(Integer, default=0)
    worker_utilization_percent = Column(Float, default=0.0)
    
    # Performance metrics
    throughput_jobs_per_second = Column(Float, default=0.0)
    latency_p50_ms = Column(Float, default=0.0)
    latency_p95_ms = Column(Float, default=0.0)
    latency_p99_ms = Column(Float, default=0.0)
    
    # API metrics
    api_rate_limit_waits = Column(Integer, default=0)
    api_rate_limit_wait_time_ms = Column(Float, default=0.0)
    
    # Error metrics
    retry_attempts = Column(Integer, default=0)
    retry_successes = Column(Integer, default=0)
    retry_failures = Column(Integer, default=0)
    
    # Timestamps
    recorded_at = Column(DateTime, default=datetime.utcnow)
    pipeline_start_time = Column(DateTime)
    pipeline_end_time = Column(DateTime)


class XOAuthToken(Base):
    """Stores OAuth 2.0 PKCE access and refresh tokens for connected X accounts."""
    __tablename__ = "x_oauth_tokens"
    
    id = Column(Integer, primary_key=True, index=True)
    user_identifier = Column(String(255), default="default_user", unique=True, index=True)
    x_user_id = Column(String(255), nullable=True)
    x_username = Column(String(255), nullable=True)
    x_name = Column(String(255), nullable=True)
    access_token = Column(Text, nullable=False)
    refresh_token = Column(Text, nullable=True)
    token_type = Column(String(50), default="bearer")
    expires_at = Column(DateTime, nullable=True)
    scopes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class DiscoveredEmailCache(Base):
    """Caches discovered and verified emails, MX records, and corporate patterns."""
    __tablename__ = "discovered_email_cache"

    id = Column(Integer, primary_key=True, index=True)
    company = Column(String(255), index=True)
    domain = Column(String(255), index=True)
    person_name = Column(String(255))
    email = Column(String(255), index=True)
    title = Column(String(255))
    confidence_score = Column(Float, default=70.0)
    source = Column(String(100))  # dorking, github, hunter, apollo, pattern, clearbit
    mail_provider = Column(String(100))  # Google Workspace, Microsoft 365, Custom
    verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class TargetCompanyRecord(Base):
    """Database-backed target company list to replace singleton config/target_companies.yml."""
    __tablename__ = "target_companies"

    id = Column(Integer, primary_key=True, index=True)
    user_identifier = Column(String(255), default="default_user", index=True)
    name = Column(String(255), nullable=False, index=True)
    domain = Column(String(255), nullable=False)
    tier = Column(String(50), default="tier1")  # tier1, fintech, ai_ml, accelerator, gcc, enterprise
    industry = Column(String(100), nullable=True)
    headquarters = Column(String(255), nullable=True)
    funding_stage = Column(String(100), nullable=True)
    signal_score = Column(Float, default=85.0)
    signal_notes = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class OutreachFunnelEvent(Base):
    """Tracks conversion events from lead discovery to interview/offer."""
    __tablename__ = "outreach_funnel_events"

    id = Column(Integer, primary_key=True, index=True)
    user_identifier = Column(String(255), default="default_user", index=True)
    event_type = Column(String(50), nullable=False)  # lead_discovered, packet_generated, review_approved, email_sent, reply_received, interview_scheduled, offer_received
    company = Column(String(255), index=True)
    role_title = Column(String(255), nullable=True)
    contact_name = Column(String(255), nullable=True)
    contact_email = Column(String(255), nullable=True)
    channel = Column(String(50), default="email")  # email, linkedin, x_twitter, ats
    match_score = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class TelegramConnector(Base):
    """Stores Telegram bot pairing, chat IDs, preferences, and alert statistics for candidate."""
    __tablename__ = "telegram_connectors"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    user_identifier = Column(String(255), default="default_user", index=True)
    
    # Telegram Auth & Connection
    telegram_chat_id = Column(String(100), nullable=True, index=True)
    telegram_username = Column(String(100), nullable=True)
    first_name = Column(String(100), nullable=True)
    pairing_code = Column(String(64), unique=True, index=True, nullable=True)
    pairing_expires_at = Column(DateTime, nullable=True)
    is_connected = Column(Boolean, default=False)
    paired_at = Column(DateTime, nullable=True)
    
    # Push Alert Preferences
    min_match_score = Column(Float, default=90.0)  # High-match alert threshold (>= 90%)
    notify_high_match_jobs = Column(Boolean, default=True)
    notify_interview_requests = Column(Boolean, default=True)
    notify_status_changes = Column(Boolean, default=True)
    
    # Metrics
    alerts_sent_count = Column(Integer, default=0)
    actions_taken_count = Column(Integer, default=0)
    last_alert_sent_at = Column(DateTime, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User")
    alert_logs = relationship("TelegramPushAlertLog", back_populates="connector", cascade="all, delete-orphan")


class TelegramPushAlertLog(Base):
    """Audit log of dispatched push alerts and 1-click button actions."""
    __tablename__ = "telegram_push_alert_logs"

    id = Column(Integer, primary_key=True)
    connector_id = Column(Integer, ForeignKey("telegram_connectors.id"), nullable=False, index=True)
    alert_type = Column(String(50), nullable=False)  # high_match_job, interview_request, assessment, offer
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=True, index=True)
    application_id = Column(Integer, ForeignKey("applications.id"), nullable=True, index=True)
    
    title = Column(String(255), nullable=False)
    message_text = Column(Text, nullable=False)
    telegram_message_id = Column(String(100), nullable=True)
    
    # 1-Click Action callbacks
    action_taken = Column(String(50), nullable=True)  # apply_now, draft_pitch, draft_reply, view_posting, none
    action_taken_at = Column(DateTime, nullable=True)
    action_result_summary = Column(Text, nullable=True)
    
    status = Column(String(50), default="sent")  # sent, delivered, failed, simulated
    created_at = Column(DateTime, default=datetime.utcnow)

    connector = relationship("TelegramConnector", back_populates="alert_logs")
    job = relationship("Job")
    application = relationship("Application")
