"""Remember consumed import generations after private staging data is purged."""

import sqlalchemy as sa
from alembic import op

revision = "8e764ca75912"
down_revision = "b1c47c8a293e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("network_import_generation", sa.Integer(), nullable=False, server_default="0"))
    op.execute("UPDATE users SET network_import_generation = 1 WHERE id IN (SELECT user_id FROM network_import_sessions)")


def downgrade() -> None:
    op.drop_column("users", "network_import_generation")
