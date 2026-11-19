"""Persist each user's product analytics preference.

Revision ID: a7d4c9e2f610
Revises: f4c2a8e6b1d3
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a7d4c9e2f610"
down_revision: Union[str, None] = "f4c2a8e6b1d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("analytics_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "analytics_enabled")
