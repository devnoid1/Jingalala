"""Apply from a pasted link: company/title on drafts without a catalog job, and unsupported-portal requests."""

import sqlalchemy as sa
from alembic import op

revision = "b5d7f9a1c3e4"
down_revision = "a9c2e4f6b8d1"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("apply_drafts") as batch:
        batch.add_column(sa.Column("company", sa.String(255)))
        batch.add_column(sa.Column("title", sa.String(255)))
    op.create_table(
        "apply_portal_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("host", sa.String(255), nullable=False),
        sa.Column("portal", sa.String(32)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_apply_portal_requests_user_id", "apply_portal_requests", ["user_id"])
    op.create_index("ix_apply_portal_requests_host", "apply_portal_requests", ["host"])


def downgrade():
    op.drop_index("ix_apply_portal_requests_host", table_name="apply_portal_requests")
    op.drop_index("ix_apply_portal_requests_user_id", table_name="apply_portal_requests")
    op.drop_table("apply_portal_requests")
    with op.batch_alter_table("apply_drafts") as batch:
        batch.drop_column("title")
        batch.drop_column("company")
