"""gmail_send_accounts + outreach_sends: send-only Gmail connection and the send audit log

Revision ID: a1c7e3b59d02
Revises: 9c3d5f7a2b48
Create Date: 2026-11-15 12:00:00

Additive: two new tables, nothing existing is touched.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a1c7e3b59d02"
down_revision: Union[str, None] = "9c3d5f7a2b48"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "gmail_send_accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("email_address", sa.String(255), nullable=False),
        sa.Column("oauth_refresh_token_enc", sa.Text(), nullable=True),
        sa.Column("status", sa.String(30), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_gmail_send_accounts_user_id", "gmail_send_accounts", ["user_id"], unique=True)
    op.create_table(
        "outreach_sends",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id"), nullable=True),
        sa.Column("to_email", sa.String(255), nullable=False),
        sa.Column("subject", sa.String(500), nullable=False),
        sa.Column("gmail_message_id", sa.String(255), nullable=True),
        sa.Column("gmail_thread_id", sa.String(255), nullable=True),
        sa.Column("rfc_message_id", sa.String(255), nullable=True),
        sa.Column("sent_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_outreach_sends_user_id", "outreach_sends", ["user_id"])
    op.create_index("ix_outreach_sends_user_sent", "outreach_sends", ["user_id", "sent_at"])


def downgrade() -> None:
    op.drop_table("outreach_sends")
    op.drop_table("gmail_send_accounts")
