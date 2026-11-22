"""The public portfolio page, plus the older RAG portfolio's tables (kept until a cleanup migration)."""

from sqlalchemy import (
    Column, DateTime, Float, ForeignKey, Integer, String, Text,
)
from sqlalchemy.orm import relationship
from datetime import datetime

from .base import Base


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
