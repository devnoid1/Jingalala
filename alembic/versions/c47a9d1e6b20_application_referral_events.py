"""Private, append-only referral steps recorded on an application."""

import sqlalchemy as sa
from alembic import op

revision = "c47a9d1e6b20"
down_revision = "e81df5c7a204"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "application_referral_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=True),
        sa.Column("target_id", sa.Integer(), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "application_id", "idempotency_key", name="uq_referral_event_key"),
    )
    op.create_index("ix_referral_event_application", "application_referral_events", ["application_id", "occurred_at", "id"])


def downgrade() -> None:
    op.drop_index("ix_referral_event_application", table_name="application_referral_events")
    op.drop_table("application_referral_events")
