"""Persist owner-scoped Network import receipts."""

import sqlalchemy as sa
from alembic import op

revision = "d2748b31f960"
down_revision = "8e764ca75912"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_import_receipts",
        sa.Column("session_id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("preview_version", sa.String(64), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id", "source_id"], ["network_sources.user_id", "network_sources.id"],
            name="fk_network_import_receipt_source", ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    op.drop_table("network_import_receipts")
