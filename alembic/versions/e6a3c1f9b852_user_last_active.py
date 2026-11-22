"""When each account was last used, for Network retention. Existing accounts start counting from this release."""

import sqlalchemy as sa
from alembic import op

revision = "e6a3c1f9b852"
down_revision = "d58e2b7c9a31"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("last_active_at", sa.DateTime(), nullable=True))
    op.execute("UPDATE users SET last_active_at = CURRENT_TIMESTAMP")
    op.create_index("ix_users_last_active_at", "users", ["last_active_at"])


def downgrade() -> None:
    op.drop_index("ix_users_last_active_at", table_name="users")
    op.drop_column("users", "last_active_at")
