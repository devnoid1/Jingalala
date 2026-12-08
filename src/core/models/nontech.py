"""Non-tech career expansion models: Sector taxonomy, CompanyRegistry, and HiringContact.

Provides SQL persistence for curated non-tech enterprise directories, verified
career portals / ATS platforms, and discovered HR / functional hiring managers.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String

from .base import Base


class Sector(Base):
    __tablename__ = "sectors"

    id = Column(Integer, primary_key=True)
    code = Column(String(50), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    parent_code = Column(String(50), nullable=True)
    icon = Column(String(50), nullable=True)
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)


class CompanyRegistry(Base):
    __tablename__ = "company_registry"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False, index=True)
    domain = Column(String(200), unique=True, nullable=True, index=True)
    sector_code = Column(String(50), nullable=True, index=True)
    sub_sector = Column(String(100), nullable=True)
    careers_url = Column(String(500), nullable=True)
    ats_platform = Column(String(50), nullable=True, index=True)
    ats_slug = Column(String(200), nullable=True)
    hq_location = Column(String(200), nullable=True)
    employee_count_range = Column(String(50), nullable=True)
    hiring_volume = Column(String(20), nullable=True)
    india_presence = Column(Boolean, default=True)
    naukri_url = Column(String(500), nullable=True)
    linkedin_company_id = Column(String(100), nullable=True)
    careers_verified_at = Column(DateTime, nullable=True)
    source = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class HiringContact(Base):
    __tablename__ = "hiring_contacts"

    id = Column(Integer, primary_key=True)
    name = Column(String(200), nullable=False)
    email = Column(String(200), nullable=True, index=True)
    email_confidence = Column(Float, default=0.0)
    title = Column(String(200), nullable=True)
    department = Column(String(100), nullable=True, index=True)
    seniority = Column(String(50), nullable=True, index=True)
    company_id = Column(Integer, ForeignKey("company_registry.id", ondelete="SET NULL"), nullable=True)
    company_name = Column(String(200), nullable=False, index=True)
    company_domain = Column(String(200), nullable=True)
    sector_code = Column(String(50), nullable=True, index=True)
    source = Column(String(100), nullable=True)
    hiring_relevance = Column(Float, default=0.5)
    is_verified = Column(Boolean, default=False)
    verified_at = Column(DateTime, nullable=True)
    last_contacted = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
