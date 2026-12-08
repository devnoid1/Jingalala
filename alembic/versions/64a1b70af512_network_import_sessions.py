"""Add private Network import sessions."""

import sqlalchemy as sa
from alembic import op

revision = "64a1b70af512"
down_revision = "2b814d6c9ef0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_import_sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("manifest", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("network_import_sessions")
