"""Add employer form previews and submission receipts."""

import sqlalchemy as sa
from alembic import op

revision = "c48a91d7e206"
down_revision = "ab42e71fd503"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "apply_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="SET NULL")),
        sa.Column("board", sa.String(100), nullable=False),
        sa.Column("posting_id", sa.String(18), nullable=False),
        sa.Column("draft_revision", sa.String(36), nullable=False),
        sa.Column("preview_revision", sa.String(36), nullable=False),
        sa.Column("form", sa.Text(), nullable=False),
        sa.Column("values", sa.Text(), nullable=False),
        sa.Column("consent_at", sa.DateTime(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(255)),
        sa.Column("receipt", sa.Text()),
        sa.Column("credits_charged", sa.Integer(), nullable=False),
        sa.Column("credits_refunded", sa.Boolean(), nullable=False),
        sa.Column("approved_at", sa.DateTime()),
        sa.Column("submit_attempted_at", sa.DateTime()),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "job_id", name="uq_apply_runs_user_job"),
        sa.UniqueConstraint("user_id", "board", "posting_id", name="uq_apply_runs_user_posting"),
    )
    op.create_index("ix_apply_runs_state_attempt", "apply_runs", ["state", "submit_attempted_at"])


def downgrade():
    op.drop_index("ix_apply_runs_state_attempt", table_name="apply_runs")
    op.drop_table("apply_runs")
