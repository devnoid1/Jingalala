"""Proof of a sent application: a small screenshot and the text of the final page (auto-apply)."""

import sqlalchemy as sa
from alembic import op

revision = "a9c2e4f6b8d1"
down_revision = "e3a7c9d1f5b2"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "apply_proofs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("draft_id", sa.Integer(), sa.ForeignKey("apply_drafts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("image", sa.LargeBinary()),
        sa.Column("page_text", sa.Text()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("draft_id"),
    )
    op.create_index("ix_apply_proofs_user_id", "apply_proofs", ["user_id"])


def downgrade():
    op.drop_index("ix_apply_proofs_user_id", table_name="apply_proofs")
    op.drop_table("apply_proofs")
