"""Welcome credits: welcome_grants (one-way email hashes that already received the free starting credits).

Additive: one new table with no foreign key, so the code before this revision keeps working against it.

Revision ID: f6c1a3e5b7d9
Revises: e2b8d4f6a1c3
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f6c1a3e5b7d9"
down_revision: Union[str, None] = "e2b8d4f6a1c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "welcome_grants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email_hash", sa.String(length=64), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("email_hash"),
    )


def downgrade() -> None:
    op.drop_table("welcome_grants")
