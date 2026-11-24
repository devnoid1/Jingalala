"""Backfill Unicode-folded text for private Network search."""

from unicodedata import normalize

import sqlalchemy as sa
from alembic import op

revision = "f3c4e91a27bd"
down_revision = "d2748b31f960"
branch_labels = None
depends_on = None

FIELDS = ("name", "company", "title")
BATCH_SIZE = 500


def _fold(value: str | None) -> str:
    return normalize("NFC", normalize("NFC", (value or "").strip()).casefold())


def upgrade() -> None:
    for field in FIELDS:
        op.add_column("network_people", sa.Column(f"search_{field}", sa.Text(), nullable=False, server_default=""))

    people = sa.table(
        "network_people",
        sa.column("id", sa.Integer),
        *(sa.column(field, sa.Text) for field in FIELDS),
        *(sa.column(f"search_{field}", sa.Text) for field in FIELDS),
    )
    db = op.get_bind()
    page = sa.select(people.c.id, *(people.c[field] for field in FIELDS)).order_by(people.c.id).limit(BATCH_SIZE)
    update = people.update().where(people.c.id == sa.bindparam("person_id"))
    last_id = None
    while True:
        rows = db.execute(page if last_id is None else page.where(people.c.id > last_id)).mappings().all()
        if not rows:
            break
        db.execute(update, [
            {"person_id": row["id"], **{f"search_{field}": _fold(row[field]) for field in FIELDS}}
            for row in rows
        ])
        last_id = rows[-1]["id"]


def downgrade() -> None:
    for field in reversed(FIELDS):
        op.drop_column("network_people", f"search_{field}")
