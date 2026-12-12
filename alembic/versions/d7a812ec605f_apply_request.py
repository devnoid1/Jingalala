"""Record a student's per-job request to apply using saved details."""
import sqlalchemy as sa
from alembic import op

revision = "d7a812ec605f"
down_revision = "a91de47cb502"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("apply_drafts", sa.Column("requested_at", sa.DateTime(), nullable=True))


def downgrade():
    op.drop_column("apply_drafts", "requested_at")
