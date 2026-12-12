"""Bound worker recovery and remember pending application notifications."""
import sqlalchemy as sa
from alembic import op

revision = "e1a3d79b4c62"
down_revision = "b821da095c74"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("apply_drafts", sa.Column("reader_claims", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("apply_drafts", sa.Column("notice_pending", sa.Boolean(), nullable=False, server_default="0"))
    op.create_index("ix_apply_drafts_handoff", "apply_drafts", ["status", "updated_at"])


def downgrade():
    op.drop_index("ix_apply_drafts_handoff", table_name="apply_drafts")
    op.drop_column("apply_drafts", "notice_pending")
    op.drop_column("apply_drafts", "reader_claims")
