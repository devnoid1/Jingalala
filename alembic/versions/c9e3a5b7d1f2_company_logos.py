"""Company logos for the Jobs page (shared catalog table).

Revision ID: c9e3a5b7d1f2
Revises: a7d4c9e2f610
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c9e3a5b7d1f2"
down_revision: Union[str, None] = "a7d4c9e2f610"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "company_logos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_key", sa.String(length=200), nullable=False),
        sa.Column("name", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=True),
        sa.Column("website", sa.String(length=500), nullable=True),
        sa.Column("logo_url", sa.Text(), nullable=True),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("company_key", name="uq_company_logos_company_key"),
    )


def downgrade() -> None:
    op.drop_table("company_logos")
