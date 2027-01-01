"""Turns search matches into renderable views by reading the source modules' ORM.

This is the read-side twin of ``ContentSource``: the same sanctioned reach
across module boundaries (ADR-0002), but for display fields rather than for the
text to embed. One select per content type, plus one each for the books and the
chapters notes link to, so a page costs a fixed number of statements regardless of
the limit.

Each method drops matches whose source row is gone or marked deleted. That is not a
safety net over the cascading content keys -- it is what makes "deleted content
never surfaces" true (ADR-0002's consistency model, rule 2), and it carries real
weight for a deleted highlight, whose embedding survives until the next
backfill sweep because no foreign key can see an UPDATE of ``deleted_at``.
"""

from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import Row, Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.semantic.queries.ranked_content import (
    BookRef,
    ChapterRef,
    DigestSearchView,
    HighlightSearchView,
    NoteSearchView,
)
from src.application.semantic.queries.semantic_search import SemanticSearchMatch
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM
from src.infrastructure.notes.orm.associations import note_books, note_chapters
from src.infrastructure.notes.orm.note_model import Note as NoteORM
from src.infrastructure.reading.orm.chapter_digest_model import ChapterDigest as ChapterDigestORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


class SearchHydrationQuery:
    """Hydrates search matches into the views each content type's list renders."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _matched(
        self, matches: Sequence[SemanticSearchMatch], statement: Callable[[list[int]], Select[Any]]
    ) -> list[tuple[float, Row[Any]]]:
        """Score and source row for every match ``statement`` still selects, in ranking order.

        ``statement`` receives the match ids and must select the source rows with
        their own ``id``. Rows come back in whatever order the IN clause yields,
        so the ranking is re-imposed here from the matches themselves. One entry per
        content id, never a collision: every scan is single-type and each
        type's key column on ``embeddings`` is unique.
        """
        scores = {match.content_id: match.score for match in matches}
        if not scores:
            return []
        rows = {row.id: row for row in (await self.db.execute(statement(list(scores)))).all()}
        return [
            (score, row)
            for content_id, score in scores.items()
            if (row := rows.get(content_id)) is not None
        ]

    async def highlights(
        self, matches: Sequence[SemanticSearchMatch], user_id: int
    ) -> tuple[HighlightSearchView, ...]:
        """Hydrate highlight matches, dropping any that are gone or marked deleted."""
        matched = await self._matched(
            matches,
            lambda ids: (
                select(
                    HighlightORM.id,
                    HighlightORM.book_id,
                    BookORM.title.label("book_title"),
                    HighlightORM.chapter_id,
                    ChapterORM.name.label("chapter_name"),
                    ChapterORM.chapter_number,
                    HighlightORM.text,
                    HighlightORM.highlight_note,
                    HighlightORM.datetime,
                    BookORM.cover_file,
                    BookORM.cover_blurhash,
                )
                .join(BookORM, HighlightORM.book_id == BookORM.id)
                .outerjoin(ChapterORM, HighlightORM.chapter_id == ChapterORM.id)
                .where(
                    HighlightORM.id.in_(ids),
                    HighlightORM.user_id == user_id,
                    HighlightORM.deleted_at.is_(None),
                )
            ),
        )
        return tuple(
            HighlightSearchView(
                score=score,
                id=row.id,
                book_id=row.book_id,
                book_title=row.book_title,
                chapter_id=row.chapter_id,
                chapter_name=row.chapter_name,
                chapter_number=row.chapter_number,
                text=row.text,
                highlight_note=row.highlight_note,
                datetime=row.datetime,
                cover_file=row.cover_file,
                cover_blurhash=row.cover_blurhash,
            )
            for score, row in matched
        )

    async def notes(
        self, matches: Sequence[SemanticSearchMatch], user_id: int
    ) -> tuple[NoteSearchView, ...]:
        """Hydrate note matches together with the books and chapters each links to."""
        matched = await self._matched(
            matches,
            lambda ids: select(NoteORM.id, NoteORM.title, NoteORM.body, NoteORM.kind).where(
                NoteORM.id.in_(ids), NoteORM.user_id == user_id
            ),
        )
        note_ids = [row.id for _, row in matched]
        books = await self._note_books(note_ids, user_id)
        chapters = await self._note_chapters(note_ids, user_id)
        return tuple(
            NoteSearchView(
                score=score,
                id=row.id,
                books=books.get(row.id, ()),
                chapters=chapters.get(row.id, ()),
                title=row.title,
                body=row.body,
                kind=row.kind,
            )
            for score, row in matched
        )

    async def digests(
        self, matches: Sequence[SemanticSearchMatch], user_id: int
    ) -> tuple[DigestSearchView, ...]:
        """Hydrate digest matches, carrying their chapter and book context.

        A digest has no ``user_id`` of its own, so ownership is enforced on the
        book the chapter belongs to -- the same join the scope query uses.
        """
        matched = await self._matched(
            matches,
            lambda ids: (
                select(
                    ChapterDigestORM.id,
                    ChapterDigestORM.summary,
                    ChapterDigestORM.keypoints,
                    ChapterORM.id.label("chapter_id"),
                    ChapterORM.name.label("chapter_name"),
                    ChapterORM.chapter_number,
                    BookORM.id.label("book_id"),
                    BookORM.title.label("book_title"),
                    BookORM.cover_file,
                    BookORM.cover_blurhash,
                )
                .join(ChapterORM, ChapterDigestORM.chapter_id == ChapterORM.id)
                .join(BookORM, ChapterORM.book_id == BookORM.id)
                .where(ChapterDigestORM.id.in_(ids), BookORM.user_id == user_id)
            ),
        )
        return tuple(
            DigestSearchView(
                score=score,
                id=row.id,
                book_id=row.book_id,
                book_title=row.book_title,
                chapter_id=row.chapter_id,
                chapter_name=row.chapter_name,
                chapter_number=row.chapter_number,
                summary=row.summary,
                keypoints=tuple(row.keypoints),
                cover_file=row.cover_file,
                cover_blurhash=row.cover_blurhash,
            )
            for score, row in matched
        )

    async def _note_books(
        self, note_ids: list[int], user_id: int
    ) -> dict[int, tuple[BookRef, ...]]:
        """Group every note's linked books in one pass, rather than a query per note.

        ``note_ids`` is already restricted to the caller's own notes, but this
        re-asserts ownership on the book itself rather than trusting that --
        every other read in this module does the same.
        """
        if not note_ids:
            return {}
        stmt = (
            select(
                note_books.c.note_id,
                BookORM.id,
                BookORM.title,
                BookORM.cover_file,
                BookORM.cover_blurhash,
            )
            .join(BookORM, note_books.c.book_id == BookORM.id)
            .where(note_books.c.note_id.in_(note_ids), BookORM.user_id == user_id)
            .order_by(BookORM.id)
        )
        grouped: dict[int, list[BookRef]] = {}
        for note_id, book_id, title, cover_file, cover_blurhash in (
            await self.db.execute(stmt)
        ).all():
            grouped.setdefault(note_id, []).append(
                BookRef(
                    id=book_id,
                    title=title,
                    cover_file=cover_file,
                    cover_blurhash=cover_blurhash,
                )
            )
        return {note_id: tuple(refs) for note_id, refs in grouped.items()}

    async def _note_chapters(
        self, note_ids: list[int], user_id: int
    ) -> dict[int, tuple[ChapterRef, ...]]:
        """Group every note's linked chapters in one pass, in the order of their book."""
        if not note_ids:
            return {}
        stmt = (
            select(note_chapters.c.note_id, ChapterORM.book_id, ChapterORM.name)
            .join(ChapterORM, note_chapters.c.chapter_id == ChapterORM.id)
            .join(BookORM, ChapterORM.book_id == BookORM.id)
            .where(note_chapters.c.note_id.in_(note_ids), BookORM.user_id == user_id)
            .order_by(ChapterORM.book_id, ChapterORM.chapter_number, ChapterORM.id)
        )
        grouped: dict[int, list[ChapterRef]] = {}
        for note_id, book_id, name in (await self.db.execute(stmt)).all():
            grouped.setdefault(note_id, []).append(ChapterRef(book_id=book_id, name=name))
        return {note_id: tuple(refs) for note_id, refs in grouped.items()}
