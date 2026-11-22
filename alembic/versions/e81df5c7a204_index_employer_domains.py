"""Backfill canonical employer domains and index active catalog listings."""

import sqlalchemy as sa
from alembic import op

from src.core.employer_domains import backfill_company_domains

revision = "e81df5c7a204"
down_revision = "b946a812cf03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("company_domain", sa.String(253), nullable=True))
    backfill_company_domains(op.get_bind())
    active_domain = sa.text("company_domain IS NOT NULL AND expired_at IS NULL")
    op.create_index(
        "ix_jobs_active_company_domain", "jobs", ["company_domain"],
        postgresql_where=active_domain, sqlite_where=active_domain,
    )


def downgrade() -> None:
    op.drop_index("ix_jobs_active_company_domain", table_name="jobs")
    op.drop_column("jobs", "company_domain")
