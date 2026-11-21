"""Add the private Network directory, sources and evidence.

Revision ID: 2b814d6c9ef0
Revises: a3d5f7b9c1e2
"""

import sqlalchemy as sa
from alembic import op

revision = "2b814d6c9ef0"
down_revision = "a3d5f7b9c1e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_people",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("company", sa.String(255)),
        sa.Column("title", sa.String(255)),
        sa.UniqueConstraint("user_id", "id", name="uq_network_people_owner_id"),
    )
    op.create_table(
        "network_sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "id", name="uq_network_sources_owner_id"),
    )
    op.create_table(
        "network_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("source_key", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("company", sa.String(255)),
        sa.Column("title", sa.String(255)),
        sa.Column("profile_url", sa.String(512)),
        sa.Column("observed_at", sa.DateTime()),
        sa.Column("imported_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id", "person_id"], ["network_people.user_id", "network_people.id"],
                                name="fk_network_evidence_person", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id", "source_id"], ["network_sources.user_id", "network_sources.id"],
                                name="fk_network_evidence_source", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "id", name="uq_network_evidence_owner_id"),
        sa.UniqueConstraint("user_id", "source_id", "source_key", name="uq_network_evidence_source_key"),
    )
    op.create_index("ix_network_evidence_owner_person", "network_evidence", ["user_id", "person_id"])
    op.create_table(
        "network_identities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("evidence_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("value", sa.String(512), nullable=False),
        sa.ForeignKeyConstraint(["user_id", "evidence_id"], ["network_evidence.user_id", "network_evidence.id"],
                                name="fk_network_identity_evidence", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "evidence_id", "kind", "value", name="uq_network_identity_claim"),
    )
    op.create_index("ix_network_identity_key", "network_identities", ["user_id", "kind", "value"])


def downgrade() -> None:
    op.drop_table("network_identities")
    op.drop_table("network_evidence")
    op.drop_table("network_sources")
    op.drop_table("network_people")
