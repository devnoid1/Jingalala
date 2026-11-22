"""Interview Coach: interview_preps (one pack per user and job) and interview_answers (practice attempts).

Additive: two new tables.

Revision ID: a3d5f7b9c1e2
Revises: f6c1a3e5b7d9
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a3d5f7b9c1e2"
down_revision: Union[str, None] = "f6c1a3e5b7d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "interview_preps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("pack", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("user_id", "job_id", name="uq_interview_preps_user_job"),
    )
    op.create_index("ix_interview_preps_user_id", "interview_preps", ["user_id"])
    op.create_index("ix_interview_preps_job_id", "interview_preps", ["job_id"])
    op.create_table(
        "interview_answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.String(length=16), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("result", sa.Text(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_interview_answers_user_id", "interview_answers", ["user_id"])
    op.create_index("ix_interview_answers_job_id", "interview_answers", ["job_id"])


def downgrade() -> None:
    op.drop_index("ix_interview_answers_job_id", table_name="interview_answers")
    op.drop_index("ix_interview_answers_user_id", table_name="interview_answers")
    op.drop_table("interview_answers")
    op.drop_index("ix_interview_preps_job_id", table_name="interview_preps")
    op.drop_index("ix_interview_preps_user_id", table_name="interview_preps")
    op.drop_table("interview_preps")
