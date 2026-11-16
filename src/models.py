from sqlalchemy import (
    Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint,
    func, text,
)
from sqlalchemy.orm import DeclarativeBase, relationship
from datetime import datetime

class Base(DeclarativeBase):
    pass

class User(Base):
    """Multi-tenant User account for SaaS commercialization."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    clerk_user_id = Column(String(255), unique=True, nullable=True, index=True)
    auth_user_id = Column(String(64), unique=True, nullable=True, index=True)  # Supabase Auth user id (the token's `sub`)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(500), nullable=True)
    full_name = Column(String(255), nullable=True)
    subscription_tier = Column(String(50), default="free")  # free, starter, pro, unlimited
    credits_balance = Column(Integer, default=50)  # Complimentary starting credits
    is_active = Column(Boolean, default=True)
    is_superuser = Column(Boolean, default=False)
    stripe_customer_id = Column(String(255), nullable=True)
    stripe_subscription_id = Column(String(255), nullable=True)
    dodo_subscription_id = Column(String(255), nullable=True, index=True)  # resolves renewal payments that carry no metadata
    subscription_status = Column(String(50), default="active")  # active, past_due, canceled
    current_period_end = Column(DateTime, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    applications = relationship("Application", back_populates="user")
    resumes = relationship("Resume", back_populates="user")
    credit_transactions = relationship("CreditTransaction", back_populates="user")
    contacts = relationship("Contact", back_populates="user", cascade="all, delete-orphan")
    outreach_records = relationship("OutreachRecord", back_populates="user", cascade="all, delete-orphan")

class CreditTransaction(Base):
    """Audit log of credit additions, purchases, and AI generation/application deductions."""
    __tablename__ = "credit_transactions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False)  # e.g. -1 for tailor, +100 for top-up
    balance_after = Column(Integer, nullable=False)
    action = Column(String(100), nullable=False)  # "welcome_bonus", "resume_tailor", "workday_apply", "nextraise_apply", "topup"
    reference_id = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="credit_transactions")

class PaymentEvent(Base):
    """One row per payment-provider event that granted or changed something (idempotency).

    Providers retry webhooks and send several events per purchase; the unique (provider, event_key)
    makes "grant credits for payment X" happen at most once, even under concurrent deliveries.
    """
    __tablename__ = "payment_events"
    __table_args__ = (UniqueConstraint("provider", "event_key", name="uq_payment_events_provider_key"),)

    id = Column(Integer, primary_key=True)
    provider = Column(String(32), nullable=False)
    event_key = Column(String(255), nullable=False)      # e.g. "payment:pay_123" (what was granted for)
    event_type = Column(String(100), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class ContactLookup(Base):
    """One user's paid "who can I contact about this job?" lookup (Jobify). One row per (user, job).

    status: queued -> running -> done | failed. `result` is the JSON list of contacts (see
    src/jobify/services/contact_lookup.py). Credits are charged when the row is created and refunded
    when the lookup fails or finds nothing (credits_refunded).
    """
    __tablename__ = "contact_lookups"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_contact_lookups_user_job"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(16), nullable=False, default="queued")
    result = Column(Text, nullable=True)            # JSON list of contacts
    error = Column(String(300), nullable=True)
    credits_charged = Column(Integer, nullable=False, default=0)
    credits_refunded = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)


class ResumeProfile(Base):
    """A user's structured profile for resume writing (Jobify). `data` is a ProfileData JSON document
    (src/jobify/services/tailoring/profile_data.py): the only source of facts for tailored resumes."""
    __tablename__ = "resume_profiles"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    data = Column(Text, nullable=False, default="{}")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class UserOnboarding(Base):
    """Jobify welcome flow: what the user told us about their search (validated choices, see
    src/jobify/services/onboarding.py). `answers` is JSON; one row per user, saved step by step."""
    __tablename__ = "user_onboarding"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    answers = Column(Text, nullable=False, default="{}")
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class RagChunk(Base):
    """One retrievable passage for the RAG assistant (src/jobify/services/rag/).

    scope='catalog': shared public data (jobs, companies, founder names/roles; never emails), user_id NULL.
    scope='user':    one user's own data (resume profile, applications), user_id required, only ever read through
                     the owner's id. The CHECK below makes a row that mixes the two impossible.
    `embedding` is text "[f1,f2,...]". On PostgreSQL the migration upgrades the column to pgvector's vector(1024)
    (plus an HNSW index) when the extension is available; the ORM treats it as opaque text either way."""
    __tablename__ = "rag_chunks"
    __table_args__ = (
        CheckConstraint("(scope = 'catalog' AND user_id IS NULL) OR (scope = 'user' AND user_id IS NOT NULL)",
                        name="ck_rag_chunks_scope_owner"),
        Index("ix_rag_chunks_scope_user", "scope", "user_id"),
        Index("ix_rag_chunks_source", "scope", "user_id", "source_type", "source_id"),
    )

    id = Column(Integer, primary_key=True)
    scope = Column(String(10), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    source_type = Column(String(24), nullable=False)      # job | company | founder | profile | resume | application
    source_id = Column(String(64), nullable=False)
    chunk_no = Column(Integer, nullable=False, default=0)
    title = Column(String(300), nullable=False, default="")
    content = Column(Text, nullable=False)
    content_hash = Column(String(64), nullable=False)
    embedding = Column(Text, nullable=True)
    embedding_model = Column(String(80), nullable=True)
    meta = Column(Text, nullable=False, default="{}")     # JSON: ids/links the UI can open; never contact details
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class RagQuery(Base):
    """One assistant question: only counts and outcome (for rate limits and usage), never the question or answer."""
    __tablename__ = "rag_queries"
    __table_args__ = (Index("ix_rag_queries_user_created", "user_id", "created_at"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    scope = Column(String(10), nullable=False, default="all")   # all | catalog | me
    sources_used = Column(Integer, nullable=False, default=0)
    answered = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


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


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        # Jobify list: WHERE expired_at IS NULL ORDER BY fetched_at DESC (partial index).
        Index("ix_jobs_active_fetched_at", "fetched_at",
              postgresql_where=text("expired_at IS NULL"), sqlite_where=text("expired_at IS NULL")),
    )
    
    id = Column(Integer, primary_key=True)
    job_id = Column(String(255), unique=True, nullable=False)
    title = Column(String(500), nullable=False)
    company = Column(String(500))
    location = Column(String(500))
    description = Column(Text)
    url = Column(Text)
    source = Column(String(100))
    posted_date = Column(DateTime)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    # External job intelligence metadata (JobDataAPI / AI Dev Jobs)
    provider_id = Column(String(255))
    company_website = Column(Text)
    salary_min = Column(Float)
    salary_max = Column(Float)
    salary_currency = Column(String(10))
    has_remote = Column(Boolean)
    work_mode = Column(String(50))
    experience_level = Column(String(100))  # e.g. "Lead / Staff / Principal", "Mid-level, Senior"
    tags = Column(Text)  # JSON array
    skill_keys = Column(Text)  # JSON array of vocabulary skills found in the posting, derived at ingest (job_facets.py); NULL = not computed yet
    expired_at = Column(DateTime)
    provider_payload = Column(Text)  # JSON provider record for traceability
    provider_sources = Column(Text)  # JSON array of all providers that corroborated this role
    
    # Relationships
    applications = relationship("Application", back_populates="job")

# Founders "hiring" check matches company names case-insensitively (expression index).
Index("ix_jobs_company_lower", func.lower(Job.company))


class UserJob(Base):
    """Per-user state on a shared Job row (Jobify saved / applied). Jobs stay a shared catalog."""
    __tablename__ = "user_jobs"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_user_jobs_user_job"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id = Column(Integer, ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    saved_at = Column(DateTime, nullable=True)
    applied_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class FounderUnlock(Base):
    """A user paid credits to see a portfolio company's founder contact details (Jobify Founders)."""
    __tablename__ = "founder_unlocks"
    __table_args__ = (UniqueConstraint("user_id", "company_id", name="uq_founder_unlocks_user_company"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(Integer, ForeignKey("portfolio_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    credits_spent = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)


class SavedFounderCompany(Base):
    """Per-user saved portfolio companies (Jobify Founders heart button)."""
    __tablename__ = "saved_founder_companies"
    __table_args__ = (UniqueConstraint("user_id", "company_id", name="uq_saved_founder_companies_user_company"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id = Column(Integer, ForeignKey("portfolio_companies.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Portfolio(Base):
    """A user's Jobify portfolio. `content` is the editable draft; `published_content` is the
    snapshot taken at publish time and is the only thing the public endpoint serves."""
    __tablename__ = "portfolios"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    username = Column(String(24), nullable=True, unique=True, index=True)
    status = Column(String(16), nullable=False, default="draft")  # draft | published
    content = Column(Text, nullable=False, default="{}")
    published_content = Column(Text, nullable=True)
    snapshot_at = Column(DateTime, nullable=True)  # last regenerate
    published_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ChatConversation(Base):
    """A Jobify chat thread (ask | agent mode)."""
    __tablename__ = "chat_conversations"
    __table_args__ = (Index("ix_chat_conversations_user_updated", "user_id", "updated_at"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(120), nullable=False, default="New chat")
    mode = Column(String(16), nullable=False, default="agent")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, index=True)

    messages = relationship("ChatMessage", back_populates="conversation", cascade="all, delete-orphan",
                            order_by="ChatMessage.id")


class ChatMessage(Base):
    """One turn in a chat. Assistant rows record which provider produced them and whether the
    user stopped generation (`status`), so partial replies are kept honestly."""
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True)
    conversation_id = Column(Integer, ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(16), nullable=False)  # user | assistant
    content = Column(Text, nullable=False, default="")
    mode = Column(String(16), nullable=True)
    status = Column(String(16), nullable=False, default="complete")  # complete | stopped | error
    provider = Column(String(64), nullable=True)
    usage = Column(Text, nullable=True)  # JSON from the provider (tokens), when it reports any
    created_at = Column(DateTime, default=datetime.utcnow)

    conversation = relationship("ChatConversation", back_populates="messages")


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


class StartupsGalleryCompanyRecord(Base):
    """Catalog of startups.gallery companies tracking continuous mining progress."""
    __tablename__ = "startups_gallery_companies"

    id = Column(Integer, primary_key=True)
    slug = Column(String(255), unique=True, index=True, nullable=False)
    name = Column(String(255), nullable=False, index=True)
    domain = Column(String(255), nullable=True)
    category = Column(String(100), nullable=True, index=True)
    funding = Column(String(255), nullable=True)
    location = Column(String(255), nullable=True)
    founded_year = Column(String(50), nullable=True)
    description = Column(Text, nullable=True)
    ats_url = Column(Text, nullable=True)
    investors = Column(Text, nullable=True)  # JSON-encoded list of VC investors
    jobs = Column(Text, nullable=True)  # JSON-encoded list of active open jobs
    jobs_count = Column(Integer, default=0)

    mined = Column(Boolean, default=False, index=True)
    mined_at = Column(DateTime, nullable=True)
    founders_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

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


class CandidateProfile(Base):
    """Multi-user candidate profile model to replace singleton config/profile.yml."""
    __tablename__ = "candidate_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_identifier = Column(String(255), default="default_user", unique=True, index=True)
    username = Column(String(100), unique=True, index=True, nullable=True)
    full_name = Column(String(255), nullable=False)
    headline = Column(String(500), nullable=True)  # e.g. "Staff AI / Frontend Engineer — Distributed Systems & LLM Tooling"
    email = Column(String(255), nullable=False)
    phone = Column(String(100), nullable=True)
    location = Column(String(255), nullable=True)
    linkedin_url = Column(String(500), nullable=True)
    github_url = Column(String(500), nullable=True)
    github_username = Column(String(100), nullable=True)
    portfolio_url = Column(String(500), nullable=True)
    avatar_url = Column(String(500), nullable=True)
    custom_domain = Column(String(255), nullable=True)
    is_public = Column(Boolean, default=False)
    years_of_experience = Column(Float, nullable=True)
    current_title = Column(String(255), nullable=True)
    bio_summary = Column(Text, nullable=True)
    skills = Column(Text, default="[]")  # JSON array of skills e.g. ["Python", "FastAPI", "React"]
    target_roles = Column(Text, default="[]")  # JSON array of desired titles
    target_locations = Column(Text, default="[]")  # JSON array
    min_desired_salary = Column(Float, nullable=True)
    resume_raw_text = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships for Public Portfolio & RAG
    experiences = relationship("CandidateExperience", back_populates="profile", cascade="all, delete-orphan")
    projects = relationship("CandidateProject", back_populates="profile", cascade="all, delete-orphan")
    knowledge_chunks = relationship("CandidateKnowledgeChunk", back_populates="profile", cascade="all, delete-orphan")
    chat_logs = relationship("PortfolioChatLog", back_populates="profile", cascade="all, delete-orphan")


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


class VCFirm(Base):
    """Venture Capital Firm entity (e.g. Y Combinator, Accel, Blume, Tiger Global, India Accelerator)."""
    __tablename__ = "vc_firms"

    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    website = Column(String(500), nullable=True)
    portfolio_url = Column(String(500), nullable=True)
    country_focus = Column(String(100), default="Global")
    region = Column(String(100), default="US & Global", index=True)
    last_synced_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    companies = relationship("PortfolioCompany", back_populates="vc_firm", cascade="all, delete-orphan")


class PortfolioCompany(Base):
    """Funded Portfolio Company under a specific VC firm."""
    __tablename__ = "portfolio_companies"

    id = Column(Integer, primary_key=True)
    vc_firm_id = Column(Integer, ForeignKey("vc_firms.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False, index=True)
    slug = Column(String(255), nullable=False, index=True)
    domain = Column(String(255), nullable=True, index=True)
    website = Column(String(500), nullable=True)
    logo_url = Column(Text, nullable=True)  # data/company_logos.json (src/vc_intelligence/logo_scraper.py)
    description = Column(Text, nullable=True)
    batch_or_year = Column(String(100), nullable=True)  # e.g. "W24", "Series A 2023"
    funding_stage = Column(String(100), nullable=True)  # Seed, Early Stage, Series A, Growth
    industry_tags = Column(Text, default="[]")  # JSON array string
    careers_url = Column(String(500), nullable=True)
    # Jobify Founders: real location/funding/hiring from startups.gallery & registries (import_founder_data.py)
    location = Column(String(255), nullable=True)
    funding_summary = Column(String(500), nullable=True)
    investors = Column(Text, nullable=True)  # JSON list
    jobs_count = Column(Integer, nullable=True)
    last_scraped_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    vc_firm = relationship("VCFirm", back_populates="companies")
    founders = relationship("CompanyFounder", back_populates="company", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("vc_firm_id", "slug", name="uq_vc_company_slug"),
    )


class CompanyFounder(Base):
    """Founder / Co-Founder of a portfolio company with enriched contact details."""
    __tablename__ = "company_founders"

    id = Column(Integer, primary_key=True)
    company_id = Column(Integer, ForeignKey("portfolio_companies.id"), nullable=False, index=True)
    full_name = Column(String(255), nullable=False, index=True)
    title = Column(String(255), nullable=True)  # Co-Founder & CEO, Founder & CTO, etc.
    email = Column(String(255), nullable=True, index=True)
    email_confidence = Column(Float, default=0.0)  # 0.0 to 1.0 confidence
    # True only when the address was confirmed (e.g. bounce-checked); scraped datasets are pattern guesses.
    email_verified = Column(Boolean, default=False, nullable=True)
    linkedin_url = Column(String(500), nullable=True)
    twitter_handle = Column(String(100), nullable=True)
    bio = Column(Text, nullable=True)
    source = Column(String(50), default="firecrawl")  # firecrawl, playwright, heuristic
    last_verified_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    company = relationship("PortfolioCompany", back_populates="founders")

    __table_args__ = (
        UniqueConstraint("company_id", "full_name", name="uq_company_founder_name"),
    )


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
    message_id = Column(String(255), nullable=True)
    thread_id = Column(String(255), nullable=True)
    received_at = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    mailbox = relationship("MailboxAccount", back_populates="messages")
    application = relationship("Application")
    job = relationship("Job")


class CandidateExperience(Base):
    """Work experience history item for public candidate portfolio."""
    __tablename__ = "candidate_experiences"

    id = Column(Integer, primary_key=True)
    profile_id = Column(Integer, ForeignKey("candidate_profiles.id"), nullable=False, index=True)
    company = Column(String(255), nullable=False)
    title = Column(String(255), nullable=False)
    location = Column(String(255), default="Remote")
    employment_type = Column(String(50), default="Full-time")  # Full-time, Contract, Founding
    start_date = Column(String(50), nullable=False)  # e.g. "Jan 2022"
    end_date = Column(String(50), default="Present")  # e.g. "Present" or "Nov 2024"
    is_current = Column(Boolean, default=False)
    description = Column(Text, nullable=True)
    technologies = Column(Text, default="[]")  # JSON array of tech chips e.g. ["React", "FastAPI", "TypeScript"]
    achievements = Column(Text, default="[]")  # JSON array of verified bullet accomplishments
    display_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    profile = relationship("CandidateProfile", back_populates="experiences")


class CandidateProject(Base):
    """Verified project showcase for public candidate portfolio."""
    __tablename__ = "candidate_projects"

    id = Column(Integer, primary_key=True)
    profile_id = Column(Integer, ForeignKey("candidate_profiles.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    tagline = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    github_repo_url = Column(String(500), nullable=True)
    demo_url = Column(String(500), nullable=True)
    tech_stack = Column(Text, default="[]")  # JSON array of chips e.g. ["Python", "HNSW", "Vector DB"]
    stars_count = Column(Integer, default=0)
    is_verified = Column(Boolean, default=True)
    readme_content = Column(Text, nullable=True)  # Full markdown README content for RAG indexing
    display_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    profile = relationship("CandidateProfile", back_populates="projects")


class CandidateKnowledgeChunk(Base):
    """Chunked and embedded semantic knowledge from resumes, GitHub READMEs, and projects for RAG."""
    __tablename__ = "candidate_knowledge_chunks"

    id = Column(Integer, primary_key=True)
    profile_id = Column(Integer, ForeignKey("candidate_profiles.id"), nullable=False, index=True)
    chunk_text = Column(Text, nullable=False)
    source_type = Column(String(50), nullable=False)  # resume, github_readme, project, experience
    source_title = Column(String(255), nullable=False)  # e.g. "Resume: Senior Frontend Engineer", "GitHub: vector-indexer README"
    source_url = Column(String(500), nullable=True)
    embedding = Column(Text, nullable=False)  # JSON-serialized float array (128-dim)
    metadata_json = Column(Text, default="{}")  # JSON extra metadata
    created_at = Column(DateTime, default=datetime.utcnow)

    profile = relationship("CandidateProfile", back_populates="knowledge_chunks")


class PortfolioChatLog(Base):
    """Audit log of recruiter Q&A sessions with the candidate's interactive RAG chatbot."""
    __tablename__ = "portfolio_chat_logs"

    id = Column(Integer, primary_key=True)
    profile_id = Column(Integer, ForeignKey("candidate_profiles.id"), nullable=False, index=True)
    session_id = Column(String(100), nullable=False, index=True)
    recruiter_question = Column(Text, nullable=False)
    ai_answer = Column(Text, nullable=False)
    citations_json = Column(Text, default="[]")  # JSON list of cited source chunks
    confidence_score = Column(Float, default=0.95)
    recruiter_ip_hash = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    profile = relationship("CandidateProfile", back_populates="chat_logs")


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



class CatalogRefreshRun(Base):
    """One scheduled refresh of the shared job catalog (src/tasks.refresh_job_catalog).

    Operational record, not user data: no user_id, read only via the admin endpoint
    GET /api/admin/catalog-runs. A row left in "running" means the chord callback never
    fired (worker died, Redis lost the chord); src/services/catalog_runs reports it as stuck.
    """
    __tablename__ = "catalog_refresh_runs"

    id = Column(Integer, primary_key=True)
    task_id = Column(String(64), nullable=True)
    status = Column(String(16), nullable=False, default="running", index=True)  # running|ok|partial|failed
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    finished_at = Column(DateTime, nullable=True)
    queries = Column(Integer, nullable=False, default=0)
    new_jobs = Column(Integer, nullable=False, default=0)
    results = Column(Text, nullable=True)  # JSON [{query, stored, error}]


def fit_to_columns(model, values: dict) -> dict:
    """Clip string values to their column's declared length (e.g. String(100)).

    Postgres rejects an over-long value and aborts the whole transaction; SQLite silently
    accepts it, so the bug only shows up in production. Job providers send free text, so
    every insert path for shared catalog rows goes through this.
    """
    out = dict(values)
    for column in model.__table__.columns:
        limit = getattr(column.type, "length", None)
        value = out.get(column.name)
        if limit and isinstance(value, str) and len(value) > limit:
            out[column.name] = value[:limit]
    return out
