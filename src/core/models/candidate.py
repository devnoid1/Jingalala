"""The matching profile (Jobs Match %) and the experience/projects it was built from."""

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base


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
