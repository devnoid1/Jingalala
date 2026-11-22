"""Private user-confirmed company name pairs."""

import sqlalchemy as sa
from alembic import op

revision = "b946a812cf03"
down_revision = "f3c4e91a27bd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_company_aliases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("first_name", sa.String(255), nullable=False),
        sa.Column("second_name", sa.String(255), nullable=False),
        sa.Column("first_key", sa.Text(), nullable=False),
        sa.Column("second_key", sa.Text(), nullable=False),
    )
    op.create_index("ix_network_company_aliases_user_id", "network_company_aliases", ["user_id"])


def downgrade() -> None:
    op.drop_table("network_company_aliases")
