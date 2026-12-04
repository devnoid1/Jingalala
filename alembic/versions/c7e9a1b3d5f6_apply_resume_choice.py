"""Which resume an application draft sends: the one tailored for the job (default) or the original."""

import sqlalchemy as sa
from alembic import op

revision = "c7e9a1b3d5f6"
down_revision = "b5d7f9a1c3e4"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("apply_drafts") as batch:
        batch.add_column(sa.Column("resume_choice", sa.String(16)))


def downgrade():
    with op.batch_alter_table("apply_drafts") as batch:
        batch.drop_column("resume_choice")
