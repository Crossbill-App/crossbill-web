"""A Chapter Digest's questions become rows of chapter_digest_questions

Each entry of chapter_digests.questions, a JSON list of question, AI answer and user
answer, becomes a row keyed by its digest and its position in the list. The column
is then dropped. A row records when its question was generated, which for a moved
question is when its digest was, and when the user last changed its answer, which
no moved question has: the JSON never recorded it.

Downgrade moves the rows back into the column.

Revision ID: 132
Revises: 131
"""

from collections import defaultdict
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "132"
down_revision: str | Sequence[str] | None = "131"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROWS = "chapter_digest_questions"


def upgrade() -> None:
    """Create the question rows, move each digest's questions into them, then drop the column."""
    op.create_table(
        ROWS,
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "chapter_digest_id",
            sa.Integer(),
            sa.ForeignKey("chapter_digests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("user_answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_chapter_digest_questions_chapter_digest_id", ROWS, ["chapter_digest_id"])
    _move_questions_to_rows(op.get_bind())
    op.drop_column("chapter_digests", "questions")


def downgrade() -> None:
    """Restore the column, move the question rows back into it, then drop the rows' table."""
    op.add_column(
        "chapter_digests",
        sa.Column(
            "questions",
            postgresql.JSONB(none_as_null=True),
            nullable=False,
            server_default="[]",
        ),
    )
    _move_questions_to_json(op.get_bind())
    op.drop_table(ROWS)


def _tables() -> tuple[sa.TableClause, sa.TableClause]:
    digests = sa.table(
        "chapter_digests",
        sa.column("id"),
        sa.column("questions", sa.JSON),
        sa.column("generated_at"),
    )
    rows = sa.table(
        ROWS,
        sa.column("chapter_digest_id"),
        sa.column("position"),
        sa.column("question"),
        sa.column("answer"),
        sa.column("user_answer"),
        sa.column("created_at"),
    )
    return digests, rows


def _move_questions_to_rows(connection: sa.Connection) -> None:
    digests, rows = _tables()
    values = [
        {
            "chapter_digest_id": digest_id,
            "position": position,
            "question": entry["question"],
            "answer": entry["answer"],
            "user_answer": entry.get("user_answer") or "",
            "created_at": generated_at,
        }
        for digest_id, questions, generated_at in connection.execute(
            sa.select(digests.c.id, digests.c.questions, digests.c.generated_at)
        )
        for position, entry in enumerate(questions or [])
    ]
    if values:
        connection.execute(rows.insert(), values)


def _move_questions_to_json(connection: sa.Connection) -> None:
    digests, rows = _tables()
    questions: dict[int, list[dict[str, str]]] = defaultdict(list)
    query = sa.select(
        rows.c.chapter_digest_id, rows.c.question, rows.c.answer, rows.c.user_answer
    ).order_by(rows.c.chapter_digest_id, rows.c.position)
    for digest_id, question, answer, user_answer in connection.execute(query):
        questions[digest_id].append(
            {"question": question, "answer": answer, "user_answer": user_answer}
        )
    for digest_id, entries in questions.items():
        connection.execute(
            digests.update().where(digests.c.id == digest_id).values(questions=entries)
        )
