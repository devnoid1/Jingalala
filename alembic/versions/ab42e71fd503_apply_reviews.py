"""Store candidate-reviewed application drafts."""

import sqlalchemy as sa
from alembic import op

revision = "ab42e71fd503"
down_revision = "8bf4a762d109"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "apply_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("posting_url", sa.Text(), nullable=False),
        sa.Column("company", sa.String(500), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("revision", sa.String(36), nullable=False),
        sa.Column("fields", sa.Text(), nullable=False),
        sa.Column("consent_at", sa.DateTime(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime()),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "job_id", name="uq_apply_reviews_user_job"),
    )


def downgrade():
    op.drop_table("apply_reviews")
