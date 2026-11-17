"""The shared job catalog, each user's saved/applied flags on it, and the catalog refresh log."""

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint,
    func, text,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base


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
