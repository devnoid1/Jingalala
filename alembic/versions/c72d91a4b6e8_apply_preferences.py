"""Add application preferences, consent, and ownership for answer-bank rows."""

import sqlalchemy as sa
from alembic import context, op

from src.core.ats import ats_type_for_url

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
    if not context.is_offline_mode():
        _backfill_ats_types()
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
    # Existing rows have no reliable owner and stay in the legacy bank.
    with op.batch_alter_table("answered_questions") as batch:
        batch.add_column(sa.Column("user_id", sa.Integer()))
        batch.create_foreign_key("fk_answered_questions_user_id", "users", ["user_id"], ["id"], ondelete="CASCADE")
        batch.create_index("ix_answered_questions_user", ["user_id", "normalized_question"], unique=True)


def _backfill_ats_types():
    jobs = sa.table("jobs", sa.column("id", sa.Integer), sa.column("url", sa.Text), sa.column("ats_type", sa.String))
    conn = op.get_bind()
    last_id = 0
    while True:
        rows = conn.execute(
            sa.select(jobs.c.id, jobs.c.url).where(jobs.c.id > last_id).order_by(jobs.c.id).limit(1000)
        ).all()
        if not rows:
            return
        values = [{"job_id": job.id, "detected": detected}
                  for job in rows if (detected := ats_type_for_url(job.url))]
        if values:
            conn.execute(
                jobs.update().where(jobs.c.id == sa.bindparam("job_id")).values(ats_type=sa.bindparam("detected")),
                values,
            )
        last_id = rows[-1].id


def downgrade():
    op.drop_index("ix_jobs_auto_apply", table_name="jobs")
    op.drop_column("jobs", "auto_apply_supported")
    op.drop_column("jobs", "ats_type")
    # Tenant-owned entries must never fall back into the shared legacy bank.
    op.execute("DELETE FROM answered_questions WHERE user_id IS NOT NULL")
    with op.batch_alter_table("answered_questions") as batch:
        batch.drop_index("ix_answered_questions_user")
        batch.drop_constraint("fk_answered_questions_user_id", type_="foreignkey")
        batch.drop_column("user_id")
    op.drop_table("apply_consents")
    op.drop_table("apply_settings")
    op.drop_table("apply_profiles")
