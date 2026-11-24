"""In-app job alerts for employers where the user has saved contacts: off by default, never email."""

import sqlalchemy as sa
from alembic import op

revision = "a8c2e4f6b913"
down_revision = "f1b4d7a2c95e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_preferences",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("job_alerts", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("alerts_seen_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("network_preferences")
