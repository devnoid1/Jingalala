"""nontech sectors, company_registry, hiring_contacts

Revision ID: c7d9e1f3a5b7
Revises: 8bf4a762d109
Create Date: 2026-12-02 20:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c7d9e1f3a5b7"
down_revision: Union[str, None] = "8bf4a762d109"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sectors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("parent_code", sa.String(length=50), nullable=True),
        sa.Column("icon", sa.String(length=50), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_sectors_code", "sectors", ["code"], unique=True)

    op.create_table(
        "company_registry",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("domain", sa.String(length=200), nullable=True),
        sa.Column("sector_code", sa.String(length=50), nullable=True),
        sa.Column("sub_sector", sa.String(length=100), nullable=True),
        sa.Column("careers_url", sa.String(length=500), nullable=True),
        sa.Column("ats_platform", sa.String(length=50), nullable=True),
        sa.Column("ats_slug", sa.String(length=200), nullable=True),
        sa.Column("hq_location", sa.String(length=200), nullable=True),
        sa.Column("employee_count_range", sa.String(length=50), nullable=True),
        sa.Column("hiring_volume", sa.String(length=20), nullable=True),
        sa.Column("india_presence", sa.Boolean(), nullable=True),
        sa.Column("naukri_url", sa.String(length=500), nullable=True),
        sa.Column("linkedin_company_id", sa.String(length=100), nullable=True),
        sa.Column("careers_verified_at", sa.DateTime(), nullable=True),
        sa.Column("source", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_company_registry_name", "company_registry", ["name"])
    op.create_index("ix_company_registry_domain", "company_registry", ["domain"], unique=True)
    op.create_index("ix_company_registry_sector_code", "company_registry", ["sector_code"])
    op.create_index("ix_company_registry_ats_platform", "company_registry", ["ats_platform"])

    op.create_table(
        "hiring_contacts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=200), nullable=True),
        sa.Column("email_confidence", sa.Float(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=True),
        sa.Column("department", sa.String(length=100), nullable=True),
        sa.Column("seniority", sa.String(length=50), nullable=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("company_registry.id", ondelete="SET NULL"), nullable=True),
        sa.Column("company_name", sa.String(length=200), nullable=False),
        sa.Column("company_domain", sa.String(length=200), nullable=True),
        sa.Column("sector_code", sa.String(length=50), nullable=True),
        sa.Column("source", sa.String(length=100), nullable=True),
        sa.Column("hiring_relevance", sa.Float(), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=True),
        sa.Column("verified_at", sa.DateTime(), nullable=True),
        sa.Column("last_contacted", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_hiring_contacts_email", "hiring_contacts", ["email"])
    op.create_index("ix_hiring_contacts_department", "hiring_contacts", ["department"])
    op.create_index("ix_hiring_contacts_seniority", "hiring_contacts", ["seniority"])
    op.create_index("ix_hiring_contacts_company_name", "hiring_contacts", ["company_name"])
    op.create_index("ix_hiring_contacts_sector_code", "hiring_contacts", ["sector_code"])


def downgrade() -> None:
    op.drop_table("hiring_contacts")
    op.drop_table("company_registry")
    op.drop_table("sectors")
