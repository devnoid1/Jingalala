"""jobs.skill_keys: vocabulary skills derived from a posting once, at ingest

Revision ID: 9c3d5f7a2b48
Revises: 8a2c4e6f1b37
Create Date: 2026-11-11 10:00:00

Additive and nullable: the previous release ignores the column. Existing rows are filled by
`python -m src.cli backfill-skill-keys` (and by the catalog refresh for anything left over).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "9c3d5f7a2b48"
down_revision: Union[str, None] = "8a2c4e6f1b37"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("skill_keys", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "skill_keys")
