"""Isolate candidate answers and classify existing jobs."""

import sqlalchemy as sa
from alembic import context, op

from src.core.ats import backfill_job_ats_types

revision = "8bf4a762d109"
down_revision = "c72d91a4b6e8"
branch_labels = None
depends_on = None


def _create_answers():
    op.create_table(
        "apply_answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("normalized_question", sa.String(500), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "normalized_question", name="uq_apply_answers_question"),
    )


def _move_preview_answers(conn, columns):
    # An earlier preview of this PR stored candidate answers in the legacy bank.
    names = ["user_id", "question_text", "normalized_question", "answer_text", "approved", "created_at", "updated_at"]
    legacy = sa.table("answered_questions", *(columns[name] for name in names))
    private = sa.table("apply_answers", *(sa.column(name) for name in names))
    owned = legacy.c.user_id.is_not(None)
    already_saved = sa.select(private.c.user_id).where(
        private.c.user_id == legacy.c.user_id, private.c.normalized_question == legacy.c.normalized_question,
    ).exists()
    conn.execute(private.insert().from_select(names, sa.select(legacy).where(owned, ~already_saved)))
    conn.execute(legacy.delete().where(owned))
    with op.batch_alter_table("answered_questions") as batch:
        batch.drop_index("ix_answered_questions_user")
        batch.drop_constraint("fk_answered_questions_user_id", type_="foreignkey")
        batch.drop_column("user_id")


def upgrade():
    if context.is_offline_mode():
        _create_answers()
        return
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if not inspector.has_table("apply_answers"):
        _create_answers()
    legacy_columns = {column["name"]: sa.column(column["name"], column["type"])
                      for column in inspector.get_columns("answered_questions")}
    if "user_id" in legacy_columns:
        _move_preview_answers(conn, legacy_columns)
    if conn.dialect.name == "postgresql":
        # Commit the preceding revision so the jobs table's DDL lock is released
        # before scanning the catalog. The backfill is safe to retry.
        with op.get_context().autocommit_block():
            backfill_job_ats_types(conn)
    else:
        backfill_job_ats_types(conn)


def downgrade():
    # Drop candidate answers without copying them into the shared legacy bank.
    op.drop_table("apply_answers")
