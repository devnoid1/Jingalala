"""Employer-portal logins Jingalala creates for the candidate (auto-apply Phase 2b, Workday)."""

import sqlalchemy as sa
from alembic import op

revision = "e3a7c9d1f5b2"
down_revision = "d81e5f3a9c27"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "apply_portal_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("portal", sa.String(32), nullable=False),
        sa.Column("site", sa.String(255), nullable=False),
        sa.Column("login_email", sa.String(255), nullable=False),
        sa.Column("password_encrypted", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("verified_at", sa.DateTime()),
        sa.Column("last_used_at", sa.DateTime()),
        sa.UniqueConstraint("user_id", "portal", "site", name="uq_apply_portal_accounts_site"),
    )
    op.create_index("ix_apply_portal_accounts_user_id", "apply_portal_accounts", ["user_id"])


def downgrade():
    op.drop_index("ix_apply_portal_accounts_user_id", table_name="apply_portal_accounts")
    op.drop_table("apply_portal_accounts")
