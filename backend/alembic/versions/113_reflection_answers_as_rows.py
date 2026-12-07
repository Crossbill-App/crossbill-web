"""A Book Reflection's answers become rows keyed by question

The four answer columns of book_reflections move into book_reflection_notes, which
already holds the linked notes, as rows whose new question column names the
question they answer. Its primary key then gives a note one role per reflection,
and a partial unique index gives a question one answer. Where a note was both an
answer and a linked note it stays the answer; where it answered two questions it
stays the earlier question's answer and the later question becomes unanswered.

Downgrade moves the answers back to their columns. The dropped roles do not come back.

Revision ID: 113
Revises: 110
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "113"
down_revision: str | Sequence[str] | None = "110"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

QUESTIONS = ("what_is_it_about", "what_does_it_say", "do_i_agree", "so_what")

ROWS = "book_reflection_notes"
QUESTION_CHECK = "ck_book_reflection_notes_question"
QUESTION_INDEX = "uq_book_reflection_notes_question"
ANSWERS_ONLY = sa.text("question IS NOT NULL")


def upgrade() -> None:
    """Move the answers into rows keyed by question, then drop their columns."""
    op.add_column(ROWS, sa.Column("question", sa.String(20), nullable=True))
    _move_answers_to_rows(op.get_bind())
    op.create_check_constraint(
        QUESTION_CHECK, ROWS, "question IN ({})".format(", ".join(f"'{q}'" for q in QUESTIONS))
    )
    op.create_index(
        QUESTION_INDEX,
        ROWS,
        ["book_reflection_id", "question"],
        unique=True,
        postgresql_where=ANSWERS_ONLY,
        sqlite_where=ANSWERS_ONLY,
    )
    for question in QUESTIONS:
        op.drop_column("book_reflections", _column(question))


def downgrade() -> None:
    """Restore the answer columns, move the answer rows into them, then drop the question column."""
    for question in QUESTIONS:
        op.add_column(
            "book_reflections",
            sa.Column(
                _column(question),
                sa.Integer(),
                sa.ForeignKey("notes.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
    op.drop_index(QUESTION_INDEX, table_name=ROWS)
    op.drop_constraint(QUESTION_CHECK, ROWS, type_="check")
    _move_answers_to_columns(op.get_bind())
    op.drop_column(ROWS, "question")


def _column(question: str) -> str:
    return f"{question}_note_id"


def _tables() -> tuple[sa.TableClause, sa.TableClause]:
    reflections = sa.table(
        "book_reflections", sa.column("id"), *map(sa.column, map(_column, QUESTIONS))
    )
    rows = sa.table(
        ROWS, sa.column("book_reflection_id"), sa.column("note_id"), sa.column("question")
    )
    return reflections, rows


def _move_answers_to_rows(connection: sa.Connection) -> None:
    reflections, rows = _tables()
    linked = set(connection.execute(sa.select(rows.c.book_reflection_id, rows.c.note_id)).tuples())
    for reflection in connection.execute(sa.select(reflections)).mappings():
        reflection_id = reflection["id"]
        answered: set[int] = set()
        for question in QUESTIONS:
            note_id = reflection[_column(question)]
            if note_id is None or note_id in answered:
                continue
            answered.add(note_id)
            if (reflection_id, note_id) in linked:
                connection.execute(
                    rows.update()
                    .where(rows.c.book_reflection_id == reflection_id, rows.c.note_id == note_id)
                    .values(question=question)
                )
            else:
                connection.execute(
                    rows.insert().values(
                        book_reflection_id=reflection_id, note_id=note_id, question=question
                    )
                )


def _move_answers_to_columns(connection: sa.Connection) -> None:
    reflections, rows = _tables()
    answers = connection.execute(
        sa.select(rows.c.book_reflection_id, rows.c.note_id, rows.c.question).where(
            rows.c.question.is_not(None)
        )
    ).tuples()
    for reflection_id, note_id, question in answers.all():
        connection.execute(
            reflections.update()
            .where(reflections.c.id == reflection_id)
            .values({_column(question): note_id})
        )
    connection.execute(rows.delete().where(rows.c.question.is_not(None)))
