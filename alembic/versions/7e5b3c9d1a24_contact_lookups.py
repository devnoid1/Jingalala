"""contact_lookups (paid "find the founder / CTO / engineering manager for this job" lookups)

Revision ID: 7e5b3c9d1a24
Revises: 6d4a7e2b9c13
Create Date: 2026-11-10 21:00:00

One row per (user, job). Additive: the previous release ignores the table.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "7e5b3c9d1a24"
down_revision: Union[str, None] = "6d4a7e2b9c13"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "contact_lookups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("result", sa.Text(), nullable=True),
        sa.Column("error", sa.String(length=300), nullable=True),
        sa.Column("credits_charged", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("credits_refunded", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("user_id", "job_id", name="uq_contact_lookups_user_job"),
    )
    op.create_index("ix_contact_lookups_user_id", "contact_lookups", ["user_id"])
    op.create_index("ix_contact_lookups_job_id", "contact_lookups", ["job_id"])


def downgrade() -> None:
    op.drop_index("ix_contact_lookups_job_id", table_name="contact_lookups")
    op.drop_index("ix_contact_lookups_user_id", table_name="contact_lookups")
    op.drop_table("contact_lookups")
