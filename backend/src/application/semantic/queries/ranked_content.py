"""Read model for the grouped response every ranked read shares.

Every read that ranks the index -- global search, the assistant's search of Own
Content and /semantic/related -- hydrates through here.
These views read each source module's own display columns rather than the
*embedding input*, which is text truncated at ``MAX_EMBEDDABLE_CHARS`` and
lossily concatenated, and so cannot render a note's title as a title.

Every view carries its ``score`` -- cosine similarity on one scale for all three
types -- so a client is free to merge the groups back into one ranked list.

Ids are chosen for navigation. A digest carries both ``id`` (the embedded content unit)
and ``chapter_id`` (what the chapter view opens on), and a note carries every
book it links to rather than one ``book_id``, because a note genuinely has no
single book.

These are view DTOs, not domain entities: they exist to be rendered and must
never be fed back into a command. See ``docs/adr/0001-read-models-and-query-services.md``.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime as dt
from typing import Protocol

from src.application.semantic.content_type import ContentType
from src.application.semantic.queries.semantic_search import SemanticSearchMatch


@dataclass(frozen=True)
class BookRef:
    """A book as a search result names it."""

    id: int
    title: str
    cover_file: str | None
    cover_blurhash: str | None


@dataclass(frozen=True)
class BookSearchView:
    """A book matched by its own title or author, so it carries no similarity score."""

    id: int
    title: str
    authors: str | None
    cover_file: str | None
    cover_blurhash: str | None


@dataclass(frozen=True)
class HighlightSearchView:
    """A matched highlight, with what a highlight list row shows."""

    score: float
    id: int
    book_id: int
    book_title: str
    chapter_id: int | None
    chapter_name: str | None
    chapter_number: int | None
    text: str
    highlight_note: str | None
    datetime: dt
    cover_file: str | None
    cover_blurhash: str | None


@dataclass(frozen=True)
class ChapterRef:
    """A chapter a note is linked to, as a search result names it."""

    book_id: int
    name: str


@dataclass(frozen=True)
class NoteSearchView:
    """A matched note. ``books`` may be empty -- a note need not link to any."""

    score: float
    id: int
    books: tuple[BookRef, ...]
    chapters: tuple[ChapterRef, ...]
    title: str
    body: str
    kind: str | None


@dataclass(frozen=True)
class DigestSearchView:
    """A matched chapter digest.

    ``id`` is the digest's own id -- the content unit that was embedded, and what the
    score belongs to. ``chapter_id`` is what a caller navigates to.
    """

    score: float
    id: int
    book_id: int
    book_title: str
    chapter_id: int
    chapter_name: str
    chapter_number: int
    summary: str
    keypoints: tuple[str, ...]
    cover_file: str | None
    cover_blurhash: str | None


@dataclass(frozen=True)
class RankedContentGroupsView:
    """Ranked matches from the index, grouped by content type, most similar first.

    What hydration produces, and the whole of what ``/semantic/related``
    answers. Global search extends it rather than the other way round: books
    matched by name are not ranked against these groups and belong to that read
    alone.
    """

    highlights: tuple[HighlightSearchView, ...]
    notes: tuple[NoteSearchView, ...]
    digests: tuple[DigestSearchView, ...]


@dataclass(frozen=True)
class GlobalSearchResultsView(RankedContentGroupsView):
    """Global search's answer: the ranked groups plus books matched by name."""

    books: tuple[BookSearchView, ...]


class SearchHydrationQueryProtocol(Protocol):
    """Port for hydrating matches into renderable views, one method per content type.

    Each method preserves the ranking order of ``matches`` and drops any match whose
    source row is gone or marked deleted -- which is what makes "deleted content never
    surfaces" true (ADR-0002's consistency model, rule 2). ``user_id`` is
    enforced again here rather than trusted from the scan.
    """

    async def highlights(
        self, matches: Sequence[SemanticSearchMatch], user_id: int
    ) -> tuple[HighlightSearchView, ...]:
        """Hydrate highlight matches, dropping any that are gone or marked deleted."""
        ...

    async def notes(
        self, matches: Sequence[SemanticSearchMatch], user_id: int
    ) -> tuple[NoteSearchView, ...]:
        """Hydrate note matches together with the books and chapters each links to."""
        ...

    async def digests(
        self, matches: Sequence[SemanticSearchMatch], user_id: int
    ) -> tuple[DigestSearchView, ...]:
        """Hydrate digest matches, carrying their chapter and book context."""
        ...


async def hydrate_by_content_type(
    page: Mapping[ContentType, Sequence[SemanticSearchMatch]],
    hydration: SearchHydrationQueryProtocol,
    user_id: int,
) -> RankedContentGroupsView:
    """Hydrate an already-chosen page, one hydration query per content type.

    Every ranked read ends here. ``/related`` calls it directly because it cannot
    hydrate a type until every type has been ranked -- its per-book cap is gated
    on the whole neighbourhood, not on one group at a time.
    """
    return RankedContentGroupsView(
        highlights=await hydration.highlights(page[ContentType.HIGHLIGHT], user_id),
        notes=await hydration.notes(page[ContentType.NOTE], user_id),
        digests=await hydration.digests(page[ContentType.DIGEST], user_id),
    )
