"""rag_chunks and rag_queries (RAG assistant), with pgvector when the database has it

Revision ID: c3e9a1d4b7f2
Revises: b7d2f4a6c8e1
Create Date: 2026-11-16

The embedding column is created as text everywhere. On PostgreSQL we then TRY to enable pgvector and convert the
column to vector(1024) with an HNSW cosine index. That attempt runs in a SAVEPOINT: if the extension is not available
(CI's plain postgres image, a managed database that does not offer it) the savepoint is rolled back, the column stays
text, the release continues, and the app searches in portable mode. A release can never fail because of pgvector.
"""

import logging
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c3e9a1d4b7f2"
down_revision: Union[str, None] = "b7d2f4a6c8e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

log = logging.getLogger("alembic.runtime.migration")
DIM = 1024


def upgrade() -> None:
    op.create_table(
        "rag_chunks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scope", sa.String(10), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("source_type", sa.String(24), nullable=False),
        sa.Column("source_id", sa.String(64), nullable=False),
        sa.Column("chunk_no", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("title", sa.String(300), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("embedding", sa.Text(), nullable=True),
        sa.Column("embedding_model", sa.String(80), nullable=True),
        sa.Column("meta", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint("(scope = 'catalog' AND user_id IS NULL) OR (scope = 'user' AND user_id IS NOT NULL)",
                           name="ck_rag_chunks_scope_owner"),
    )
    op.create_index("ix_rag_chunks_scope_user", "rag_chunks", ["scope", "user_id"])
    op.create_index("ix_rag_chunks_source", "rag_chunks", ["scope", "user_id", "source_type", "source_id"])

    op.create_table(
        "rag_queries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scope", sa.String(10), nullable=False, server_default="all"),
        sa.Column("sources_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("answered", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_rag_queries_user_created", "rag_queries", ["user_id", "created_at"])

    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    sp = bind.begin_nested()                      # SAVEPOINT
    try:
        bind.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))
        bind.execute(sa.text(f"ALTER TABLE rag_chunks ALTER COLUMN embedding TYPE vector({DIM}) USING embedding::vector"))
        bind.execute(sa.text("CREATE INDEX ix_rag_chunks_embedding_hnsw ON rag_chunks "
                             "USING hnsw (embedding vector_cosine_ops)"))
        sp.commit()
        log.info("rag_chunks.embedding is vector(%d) with an HNSW index", DIM)
    except Exception as exc:                      # extension missing or not permitted: keep the text column
        sp.rollback()
        log.warning("pgvector unavailable (%s); rag_chunks.embedding stays text and search runs in portable mode",
                    type(exc).__name__)


def downgrade() -> None:
    op.drop_index("ix_rag_queries_user_created", table_name="rag_queries")
    op.drop_table("rag_queries")
    op.drop_index("ix_rag_chunks_source", table_name="rag_chunks")
    op.drop_index("ix_rag_chunks_scope_user", table_name="rag_chunks")
    op.drop_table("rag_chunks")
