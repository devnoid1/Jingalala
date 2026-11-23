"""Let owners search their private notes on contacts: a folded copy of each note, backfilled."""

import sqlalchemy as sa
from alembic import op

from src.core.models.network import fold_contact_search

revision = "b9d4f2a6c831"
down_revision = "a8c2e4f6b913"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("network_people", sa.Column("search_note", sa.Text(), nullable=False, server_default=""))
    people = sa.table("network_people", sa.column("id", sa.Integer), sa.column("note", sa.Text), sa.column("search_note", sa.Text))
    bind = op.get_bind()
    rows = bind.execute(sa.select(people.c.id, people.c.note).where(people.c.note.isnot(None))).all()
    updates = [{"pid": pid, "folded": fold_contact_search(note)} for pid, note in rows if note]
    if updates:
        bind.execute(people.update().where(people.c.id == sa.bindparam("pid")).values(search_note=sa.bindparam("folded")), updates)


def downgrade() -> None:
    op.drop_column("network_people", "search_note")
