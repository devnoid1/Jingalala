"""Stage bounded mapped batches under expiring import sessions."""

import sqlalchemy as sa
from alembic import op

revision = "b1c47c8a293e"
down_revision = "64a1b70af512"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_import_batches",
        sa.Column("session_id", sa.String(32), sa.ForeignKey("network_import_sessions.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("batch_index", sa.Integer(), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("byte_count", sa.Integer(), nullable=False),
        sa.Column("rows", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("network_import_batches")
