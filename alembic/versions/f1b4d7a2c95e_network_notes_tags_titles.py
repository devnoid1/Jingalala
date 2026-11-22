"""Network: private notes and tags on contacts, and the function/level inferred from each title (backfilled)."""

import sqlalchemy as sa
from alembic import op

from src.core.network_titles import infer

revision = "f1b4d7a2c95e"
down_revision = "e6a3c1f9b852"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("network_people", sa.Column("title_function", sa.String(24), nullable=True))
    op.add_column("network_people", sa.Column("title_level", sa.String(16), nullable=True))
    op.add_column("network_people", sa.Column("note", sa.Text(), nullable=True))
    op.create_table(
        "network_tags",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("person_id", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(40), nullable=False),
        sa.Column("key", sa.String(40), nullable=False),
        sa.ForeignKeyConstraint(["user_id", "person_id"], ["network_people.user_id", "network_people.id"],
                                name="fk_network_tag_person", ondelete="CASCADE"),
        sa.UniqueConstraint("user_id", "person_id", "key", name="uq_network_tag"),
    )
    op.create_index("ix_network_tag_key", "network_tags", ["user_id", "key"])
    people = sa.table("network_people", sa.column("id", sa.Integer), sa.column("title", sa.String),
                      sa.column("title_function", sa.String), sa.column("title_level", sa.String))
    bind = op.get_bind()
    rows = bind.execute(sa.select(people.c.id, people.c.title).where(people.c.title.isnot(None))).all()
    updates = [{"pid": pid, "fn": fn, "lv": lv} for pid, title in rows for fn, lv in [infer(title)] if fn or lv]
    if updates:
        bind.execute(people.update().where(people.c.id == sa.bindparam("pid"))
                     .values(title_function=sa.bindparam("fn"), title_level=sa.bindparam("lv")), updates)


def downgrade() -> None:
    op.drop_index("ix_network_tag_key", table_name="network_tags")
    op.drop_table("network_tags")
    op.drop_column("network_people", "note")
    op.drop_column("network_people", "title_level")
    op.drop_column("network_people", "title_function")
