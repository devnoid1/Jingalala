"""Application form drafts the candidate reviews before submission (auto-apply Phase 1b)."""

import sqlalchemy as sa
from alembic import op

revision = "d81e5f3a9c27"
down_revision = "8bf4a762d109"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "apply_drafts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="SET NULL")),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("portal", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("fields", sa.Text(), nullable=False),
        sa.Column("signature", sa.String(64)),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("approved_revision", sa.Integer()),
        sa.Column("approved_at", sa.DateTime()),
        sa.Column("expires_at", sa.DateTime()),
        sa.Column("submitted_at", sa.DateTime()),
        sa.Column("receipt", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("credits_charged", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_apply_drafts_user_id", "apply_drafts", ["user_id"])
    op.create_index("ix_apply_drafts_job_id", "apply_drafts", ["job_id"])


def downgrade():
    op.drop_index("ix_apply_drafts_job_id", table_name="apply_drafts")
    op.drop_index("ix_apply_drafts_user_id", table_name="apply_drafts")
    op.drop_table("apply_drafts")
