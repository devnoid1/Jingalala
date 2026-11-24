"""How an inbox message was matched to an application, and which message a recorded reply came from."""

import sqlalchemy as sa
from alembic import op

revision = "d58e2b7c9a31"
down_revision = "c47a9d1e6b20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("inbound_recruiter_messages", sa.Column("match_method", sa.String(16), nullable=True))
    op.add_column("application_referral_events", sa.Column("message_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("application_referral_events", "message_id")
    op.drop_column("inbound_recruiter_messages", "match_method")
