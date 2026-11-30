"""The shared job catalog, each user's saved/applied flags on it, and the catalog refresh log."""

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint,
    false, func, text,
)
from sqlalchemy.orm import relationship, validates
from datetime import datetime

from src.core.ats import ats_type_for_url
from src.core.employer_domains import employer_domain

from .base import Base


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_auto_apply", "auto_apply_supported", "expired_at"),
        # Jobify list: WHERE expired_at IS NULL ORDER BY fetched_at DESC (partial index).
        Index("ix_jobs_active_fetched_at", "fetched_at",
              postgresql_where=text("expired_at IS NULL"), sqlite_where=text("expired_at IS NULL")),
        Index("ix_jobs_active_company_domain", "company_domain",
              postgresql_where=text("company_domain IS NOT NULL AND expired_at IS NULL"),
              sqlite_where=text("company_domain IS NOT NULL AND expired_at IS NULL")),
    )
    
    id = Column(Integer, primary_key=True)
    job_id = Column(String(255), unique=True, nullable=False)
    title = Column(String(500), nullable=False)
    company = Column(String(500))
    location = Column(String(500))
    description = Column(Text)
    url = Column(Text)
    ats_type = Column(String(32))
    auto_apply_supported = Column(Boolean, nullable=False, default=False, server_default=false())
    source = Column(String(100))
    posted_date = Column(DateTime)
    fetched_at = Column(DateTime, default=datetime.utcnow)

    # External job intelligence metadata (JobDataAPI / AI Dev Jobs)
    provider_id = Column(String(255))
    company_website = Column(Text)
    company_domain = Column(String(253))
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

    @validates("url")
    def _sync_ats_type(self, _field: str, url: str | None) -> str | None:
        detected = ats_type_for_url(url)
        if self.url != url or self.ats_type != detected:
            self.auto_apply_supported = False
        self.ats_type = detected
        return url

    @validates("company_website")
    def _sync_company_domain(self, _field: str, website: str | None) -> str | None:
        self.company_domain = employer_domain(website)
        return website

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


class CompanyLogo(Base):
    """A logo for one employer, found by src/jobify/jobs/logo_enrich.py and shown on the Jobs page.

    Shared public catalog data (no user_id). `company_key` is the employer name with case, punctuation, spacing and one
    legal suffix ignored (the same rule the Founders match uses), so a logo is only ever attached to an exact-name
    employer. `status="none"` records that we looked and found nothing reliable, so it is not retried until
    `checked_at` is old; the UI then shows the initial letter. Only https URLs are stored.
    """
    __tablename__ = "company_logos"

    id = Column(Integer, primary_key=True)
    company_key = Column(String(200), nullable=False, unique=True)
    name = Column(String(500), nullable=True)           # the employer name as the jobs spell it (for people reading the table)
    status = Column(String(8), nullable=False, default="found")        # found | none
    source = Column(String(16), nullable=True)          # ashby | lever | founders
    website = Column(String(500), nullable=True)
    logo_url = Column(Text, nullable=True)
    checked_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
