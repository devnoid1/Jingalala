"""Add the Needs-you application queue."""

import sqlalchemy as sa
from alembic import op

revision = "ba17c94621e3"
down_revision = "c48a91d7e206"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "apply_tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("apply_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("basis", sa.String(64), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime()),
        sa.UniqueConstraint("run_id", "kind", name="uq_apply_tasks_run_kind"),
    )
    op.create_index("ix_apply_tasks_user_open", "apply_tasks", ["user_id", "completed_at", "expires_at"])


def downgrade():
    op.drop_index("ix_apply_tasks_user_open", table_name="apply_tasks")
    op.drop_table("apply_tasks")
