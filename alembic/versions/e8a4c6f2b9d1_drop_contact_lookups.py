"""drop contact_lookups (the "Reach the hiring team" feature was removed)

Revision ID: e8a4c6f2b9d1
Revises: d5f1b8a2c4e6
Create Date: 2026-11-16 22:00:00

The table held per-user paid lookups of third-party contact details; the feature is gone, so the data goes too.
The code that used it was removed in the same release, so no running version reads the table. Downgrade
recreates the empty table (the rows are not recoverable).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e8a4c6f2b9d1"
down_revision: Union[str, None] = "d5f1b8a2c4e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table("contact_lookups")   # its indexes and unique constraint go with it


def downgrade() -> None:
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
