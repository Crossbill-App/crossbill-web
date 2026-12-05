"""Require the EPUB file and its length on every book, and drop file_type

Refuses to run, changing nothing, while a book lacks either: it repairs no row.
``file_type`` only ever held ``epub`` and nothing reads it.

``offsets_version`` stays nullable: NULL asks the worker for an offsets recompute.

Downgrade makes both columns optional again and restores ``file_type`` as ``epub``.

Revision ID: 095
Revises: 094
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "095"
down_revision: str | Sequence[str] | None = "094"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REQUIRED_COLUMNS = (
    ("ebook_file", sa.String(500)),
    ("total_characters", sa.Integer()),
)

BOOKS_WITHOUT_AN_EPUB = sa.text("SELECT id FROM books WHERE ebook_file IS NULL ORDER BY id")

BOOKS_WITHOUT_A_LENGTH = sa.text(
    "SELECT id FROM books WHERE ebook_file IS NOT NULL AND total_characters IS NULL ORDER BY id"
)


def upgrade() -> None:
    """Refuse unless every book has its EPUB and length, then require both."""
    _require_epub_and_length(op.get_bind())
    for column, column_type in REQUIRED_COLUMNS:
        op.alter_column("books", column, existing_type=column_type, nullable=False)
    op.drop_column("books", "file_type")


def downgrade() -> None:
    """Make the EPUB file and length optional again and restore file_type."""
    op.add_column("books", sa.Column("file_type", sa.String(10), nullable=True))
    op.execute("UPDATE books SET file_type = 'epub'")
    for column, column_type in REQUIRED_COLUMNS:
        op.alter_column("books", column, existing_type=column_type, nullable=True)


def _require_epub_and_length(connection: sa.Connection) -> None:
    without_epub = connection.execute(BOOKS_WITHOUT_AN_EPUB).scalars().all()
    without_length = connection.execute(BOOKS_WITHOUT_A_LENGTH).scalars().all()
    problems = []
    if without_epub:
        problems.append(
            f"{len(without_epub)} book(s) have no EPUB file:"
            f" book ids {', '.join(map(str, without_epub))}. No upload can give such a book"
            " its file: delete those rows from books."
        )
    if without_length:
        problems.append(
            f"{len(without_length)} book(s) have an EPUB whose length was never counted:"
            f" book ids {', '.join(map(str, without_length))}. Redeploy the release that ran"
            " before this one, set offsets_version to NULL on those books and wait until its"
            " worker's recompute_book_offsets job has counted them. Delete a book the job"
            " keeps skipping: its EPUB is missing from storage or unreadable."
        )
    if problems:
        raise RuntimeError(
            "Cannot require the EPUB file and its length on every book: "
            + " ".join(problems)
            + " Then deploy this release again."
        )
