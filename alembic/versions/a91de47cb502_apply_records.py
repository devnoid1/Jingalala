"""Retain the exact application attachment and its provenance."""

import sqlalchemy as sa
from alembic import op

revision = "a91de47cb502"
down_revision = "c7e9a1b3d5f6"
branch_labels = None
depends_on = None


def upgrade():
    for name, kind in (("resume_bytes", sa.LargeBinary()), ("resume_sha256", sa.String(64)),
                       ("resume_kind", sa.String(16)), ("attempted_at", sa.DateTime())):
        op.add_column("apply_drafts", sa.Column(name, kind))


def downgrade():
    for name in ("attempted_at", "resume_kind", "resume_sha256", "resume_bytes"):
        op.drop_column("apply_drafts", name)
