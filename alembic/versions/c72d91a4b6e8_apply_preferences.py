"""Add application preferences and consent."""

import sqlalchemy as sa
from alembic import op

revision = "c72d91a4b6e8"
down_revision = "b9d4f2a6c831"
branch_labels = None
depends_on = None


def _user_id(*, unique=False):
    return sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                     nullable=False, unique=unique)


def upgrade():
    op.add_column("jobs", sa.Column("ats_type", sa.String(32)))
    op.add_column("jobs", sa.Column("auto_apply_supported", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_jobs_auto_apply", "jobs", ["auto_apply_supported", "expired_at"])
    op.create_table(
        "apply_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user_id(unique=True),
        sa.Column("data", sa.Text(), nullable=False),
        sa.Column("eeo_encrypted", sa.Text()),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "apply_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user_id(unique=True),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("min_match", sa.SmallInteger(), nullable=False),
        sa.Column("daily_cap", sa.SmallInteger(), nullable=False),
        sa.Column("cooldown_days", sa.SmallInteger(), nullable=False),
        sa.Column("blocklist", sa.Text(), nullable=False),
        sa.Column("quiet_start_hour", sa.SmallInteger()),
        sa.Column("quiet_end_hour", sa.SmallInteger()),
        sa.Column("timezone", sa.String(64), nullable=False),
    )
    op.create_table(
        "apply_consents",
        sa.Column("id", sa.Integer(), primary_key=True),
        _user_id(),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("version", sa.String(16), nullable=False),
        sa.Column("granted_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime()),
        sa.UniqueConstraint("user_id", "kind", "version", name="uq_apply_consents"),
    )


def downgrade():
    op.drop_index("ix_jobs_auto_apply", table_name="jobs")
    op.drop_column("jobs", "auto_apply_supported")
    op.drop_column("jobs", "ats_type")
    op.drop_table("apply_consents")
    op.drop_table("apply_settings")
    op.drop_table("apply_profiles")
