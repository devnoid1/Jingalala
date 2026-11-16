"""users.auth_user_id: the Supabase Auth user id

Revision ID: d5f1b8a2c4e6
Revises: c3e9a1d4b7f2
Create Date: 2026-11-16

Additive and nullable: existing users are linked on their first Supabase sign-in, by a VERIFIED email match
(see src/auth/dependencies.py), so nothing needs backfilling and Clerk-linked accounts keep working meanwhile.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d5f1b8a2c4e6"
down_revision: Union[str, None] = "c3e9a1d4b7f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("auth_user_id", sa.String(64), nullable=True))
    op.create_index("ix_users_auth_user_id", "users", ["auth_user_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_auth_user_id", table_name="users")
    op.drop_column("users", "auth_user_id")
