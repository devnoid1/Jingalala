"""The RAG assistant: indexed passages (catalog + per-user) and the per-query counts (never the question)."""

from sqlalchemy import (
    Boolean, CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Text,
)
from datetime import datetime

from .base import Base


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
