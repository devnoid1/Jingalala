"""payment_events (webhook idempotency) + users.dodo_subscription_id

Revision ID: 6d4a7e2b9c13
Revises: 5b8e2f4c1d6a
Create Date: 2026-11-10 17:00:00

payment_events: one row per handled payment-provider event, unique on (provider, event_key), so a
webhook retry or a second event for the same payment can never grant credits twice.
users.dodo_subscription_id: lets a renewal payment that carries no checkout metadata be matched to
its user. Additive and backward compatible: the previous release ignores both.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "6d4a7e2b9c13"
down_revision: Union[str, None] = "5b8e2f4c1d6a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "payment_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("event_key", sa.String(length=255), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("provider", "event_key", name="uq_payment_events_provider_key"),
    )
    op.create_index("ix_payment_events_user_id", "payment_events", ["user_id"])

    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("dodo_subscription_id", sa.String(length=255), nullable=True))
        batch.create_index("ix_users_dodo_subscription_id", ["dodo_subscription_id"])


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_index("ix_users_dodo_subscription_id")
        batch.drop_column("dodo_subscription_id")
    op.drop_index("ix_payment_events_user_id", table_name="payment_events")
    op.drop_table("payment_events")
