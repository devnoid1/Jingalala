"""resume_reviews: ATS pointers for one user's resume against one job

Revision ID: f4c2a8e6b1d3
Revises: e8a4c6f2b9d1
Create Date: 2026-11-16 18:00:00

Additive: one new table, nothing existing is touched.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f4c2a8e6b1d3"
down_revision: Union[str, None] = "e8a4c6f2b9d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "resume_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("user_id", "job_id", name="uq_resume_reviews_user_job"),
    )
    op.create_index("ix_resume_reviews_user_id", "resume_reviews", ["user_id"])
    op.create_index("ix_resume_reviews_job_id", "resume_reviews", ["job_id"])


def downgrade() -> None:
    op.drop_index("ix_resume_reviews_job_id", table_name="resume_reviews")
    op.drop_index("ix_resume_reviews_user_id", table_name="resume_reviews")
    op.drop_table("resume_reviews")
