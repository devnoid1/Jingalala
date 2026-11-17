"""The founders directory: VC firms, their portfolio companies and founders, and per-user unlocks/saves."""

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base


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
