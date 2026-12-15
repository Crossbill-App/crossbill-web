"""Tests for EmbeddingRepository (runs against in-memory SQLite)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.semantic.content_type import ContentType
from src.application.semantic.protocols.embedding_repository import EmbeddingWrite
from src.infrastructure.semantic.orm.embedding_model import Embedding as EmbeddingORM
from src.infrastructure.semantic.repositories.embedding_repository import EmbeddingRepository
from src.models import Book, ChapterDigest, Highlight, Note
from tests.conftest import FIRST_TEN_CHARACTERS_RANGE, book_row, chapter_row, device_datetime

VECTOR = [0.1, 0.2, 0.3]
OTHER_VECTOR = [0.9, 0.8, 0.7]


def _write(
    content_type: ContentType,
    content_id: int,
    *,
    book_id: int | None = 7,
    embedding: list[float] = VECTOR,
    model_version: str = "1",
    content_hash: str = "a" * 64,
) -> EmbeddingWrite:
    return EmbeddingWrite(
        content_type=content_type,
        content_id=content_id,
        user_id=1,
        book_id=book_id,
        embedding=embedding,
        model_name="bge-m3",
        model_version=model_version,
        content_hash=content_hash,
    )


def _row(**content_key: int) -> EmbeddingORM:
    """An embedding row written past the repository, keyed by the given columns."""
    return EmbeddingORM(
        user_id=1,
        book_id=None,
        embedding=VECTOR,
        model_name="bge-m3",
        model_version="1",
        content_hash="a" * 64,
        **content_key,
    )


@pytest.fixture(autouse=True)
async def _referenced_content(db_session: AsyncSession) -> None:  # pyright: ignore[reportUnusedFunction]
    """Every id these writes use is a real foreign key, so the source rows must exist.

    Note 5 shares its id with highlight 5: the same number names two content units.
    """
    db_session.add_all(
        [
            book_row(id=1, user_id=1, title="Book one"),
            book_row(id=7, user_id=1, title="Book seven"),
            Note(id=5, user_id=1, title="Note five", body="b"),
            Note(id=11, user_id=1, title="Note eleven", body="b"),
            Note(id=42, user_id=1, title="Note forty-two", body="b"),
            Highlight(
                id=5,
                user_id=1,
                book_id=7,
                text="highlight five",
                datetime=device_datetime("2024-01-15 14:30:22"),
                content_hash="f" * 64,
                **FIRST_TEN_CHARACTERS_RANGE,
            ),
            chapter_row(id=3, book_id=7, name="Chapter three"),
        ]
    )
    await db_session.commit()
    db_session.add(
        ChapterDigest(
            id=3,
            chapter_id=3,
            summary="s",
            keypoints=[],
            questions=[],
            generated_at=datetime.now(UTC),
            ai_model="m",
        )
    )
    await db_session.commit()


@pytest.fixture
def embedding_repository(db_session: AsyncSession) -> EmbeddingRepository:
    return EmbeddingRepository(db_session)


async def _note_rows(db_session: AsyncSession) -> list[EmbeddingORM]:
    rows = await db_session.execute(
        select(EmbeddingORM).where(EmbeddingORM.note_id.is_not(None)).order_by(EmbeddingORM.note_id)
    )
    return list(rows.scalars())


class TestUpsert:
    async def test_insert_keys_the_row_by_its_content_types_column_alone(
        self, embedding_repository: EmbeddingRepository, db_session: AsyncSession
    ) -> None:
        await embedding_repository.upsert_many([_write(ContentType.NOTE, 42)])

        row = (await db_session.execute(select(EmbeddingORM))).scalar_one()
        assert (row.note_id, row.highlight_id, row.digest_id) == (42, None, None)
        assert row.book_id == 7
        assert row.embedding == VECTOR
        assert row.content_hash == "a" * 64

    @pytest.mark.parametrize(
        ("content_type", "content_id"),
        [(ContentType.NOTE, 42), (ContentType.HIGHLIGHT, 5), (ContentType.DIGEST, 3)],
    )
    async def test_second_upsert_replaces_in_place(
        self,
        embedding_repository: EmbeddingRepository,
        db_session: AsyncSession,
        content_type: ContentType,
        content_id: int,
    ) -> None:
        for embedding, content_hash, book_id in (
            (VECTOR, "a" * 64, 7),
            (OTHER_VECTOR, "b" * 64, None),
        ):
            await embedding_repository.upsert_many(
                [
                    _write(
                        content_type,
                        content_id,
                        book_id=book_id,
                        embedding=embedding,
                        model_version="2",
                        content_hash=content_hash,
                    )
                ]
            )

        rows = (await db_session.execute(select(EmbeddingORM))).scalars().all()
        assert len(rows) == 1
        assert rows[0].embedding == OTHER_VECTOR
        assert rows[0].book_id is None
        assert rows[0].content_hash == "b" * 64
        assert rows[0].model_version == "2"

    async def test_writes_every_record_of_a_slice(
        self, embedding_repository: EmbeddingRepository, db_session: AsyncSession
    ) -> None:
        await embedding_repository.upsert_many(
            [
                _write(ContentType.NOTE, 11, book_id=None, embedding=VECTOR),
                _write(ContentType.NOTE, 42, embedding=OTHER_VECTOR),
            ]
        )

        assert [(row.note_id, row.embedding) for row in await _note_rows(db_session)] == [
            (11, VECTOR),
            (42, OTHER_VECTOR),
        ]

    async def test_writes_a_slice_that_spans_content_types(
        self, embedding_repository: EmbeddingRepository, db_session: AsyncSession
    ) -> None:
        await embedding_repository.upsert_many(
            [
                _write(ContentType.NOTE, 5, content_hash="n" * 64),
                _write(ContentType.HIGHLIGHT, 5, content_hash="h" * 64),
                _write(ContentType.DIGEST, 3, content_hash="d" * 64),
            ]
        )

        rows = await db_session.execute(
            select(
                EmbeddingORM.note_id,
                EmbeddingORM.highlight_id,
                EmbeddingORM.digest_id,
                EmbeddingORM.content_hash,
            )
        )
        assert set(rows.tuples()) == {
            (5, None, None, "n" * 64),
            (None, 5, None, "h" * 64),
            (None, None, 3, "d" * 64),
        }

    async def test_gives_each_row_of_a_slice_its_own_values_on_conflict(
        self, embedding_repository: EmbeddingRepository, db_session: AsyncSession
    ) -> None:
        """One statement carries many rows, so the update must read the rejected row.

        An update built from a single captured record would write that record's
        vector over every conflicting row in the slice.
        """
        await embedding_repository.upsert_many(
            [
                _write(ContentType.NOTE, 11, embedding=VECTOR, content_hash="a" * 64),
                _write(ContentType.NOTE, 42, embedding=VECTOR, content_hash="a" * 64),
            ]
        )

        await embedding_repository.upsert_many(
            [
                _write(ContentType.NOTE, 11, embedding=[1.0, 1.0, 1.0], content_hash="b" * 64),
                _write(ContentType.NOTE, 42, embedding=OTHER_VECTOR, content_hash="c" * 64),
            ]
        )

        rows = await _note_rows(db_session)
        assert [(row.note_id, row.embedding, row.content_hash) for row in rows] == [
            (11, [1.0, 1.0, 1.0], "b" * 64),
            (42, OTHER_VECTOR, "c" * 64),
        ]

    async def test_empty_slice_writes_nothing(
        self, embedding_repository: EmbeddingRepository, db_session: AsyncSession
    ) -> None:
        await embedding_repository.upsert_many([])

        assert (await db_session.execute(select(EmbeddingORM))).scalars().all() == []


class TestGetStates:
    async def test_returns_none_when_absent(
        self, embedding_repository: EmbeddingRepository
    ) -> None:
        assert await embedding_repository.get_states(ContentType.DIGEST, [999]) == {}

    async def test_returns_stored_idempotency_state(
        self, embedding_repository: EmbeddingRepository
    ) -> None:
        await embedding_repository.upsert_many(
            [_write(ContentType.DIGEST, 3, book_id=1, content_hash="c" * 64)]
        )

        states = await embedding_repository.get_states(ContentType.DIGEST, [3])
        assert states[3].content_hash == "c" * 64
        assert states[3].model_name == "bge-m3"
        assert states[3].model_version == "1"

    async def test_returns_only_the_ids_that_are_embedded(
        self, embedding_repository: EmbeddingRepository
    ) -> None:
        """A slice asks about all its ids at once; the absent ones must simply be missing."""
        await embedding_repository.upsert_many([_write(ContentType.NOTE, 42)])

        states = await embedding_repository.get_states(ContentType.NOTE, [11, 42])

        assert list(states) == [42]

    async def test_does_not_answer_for_another_type_sharing_the_id(
        self, embedding_repository: EmbeddingRepository
    ) -> None:
        await embedding_repository.upsert_many([_write(ContentType.HIGHLIGHT, 5)])

        assert await embedding_repository.get_states(ContentType.NOTE, [5]) == {}

    async def test_empty_id_list_asks_nothing(
        self, embedding_repository: EmbeddingRepository
    ) -> None:
        assert await embedding_repository.get_states(ContentType.NOTE, []) == {}


class TestDeleteFor:
    async def test_removes_matching_row(self, embedding_repository: EmbeddingRepository) -> None:
        await embedding_repository.upsert_many(
            [_write(ContentType.NOTE, 11, book_id=None, content_hash="d" * 64)]
        )

        await embedding_repository.delete_for(ContentType.NOTE, [11])

        assert await embedding_repository.get_states(ContentType.NOTE, [11]) == {}

    async def test_leaves_another_type_sharing_the_id(
        self, embedding_repository: EmbeddingRepository
    ) -> None:
        await embedding_repository.upsert_many(
            [_write(ContentType.NOTE, 5), _write(ContentType.HIGHLIGHT, 5)]
        )

        await embedding_repository.delete_for(ContentType.HIGHLIGHT, [5])

        assert list(await embedding_repository.get_states(ContentType.NOTE, [5])) == [5]
        assert await embedding_repository.get_states(ContentType.HIGHLIGHT, [5]) == {}

    async def test_delete_absent_is_noop(self, embedding_repository: EmbeddingRepository) -> None:
        await embedding_repository.delete_for(ContentType.NOTE, [123])


class TestCascade:
    async def test_deleting_the_note_cascades_the_embedding(
        self, embedding_repository: EmbeddingRepository, db_session: AsyncSession
    ) -> None:
        await embedding_repository.upsert_many([_write(ContentType.NOTE, 42)])

        note = (await db_session.execute(select(Note).where(Note.id == 42))).scalar_one()
        await db_session.delete(note)
        await db_session.commit()

        assert await embedding_repository.get_states(ContentType.NOTE, [42]) == {}

    async def test_deleting_the_highlight_cascades_the_embedding(
        self, embedding_repository: EmbeddingRepository, db_session: AsyncSession
    ) -> None:
        await embedding_repository.upsert_many([_write(ContentType.HIGHLIGHT, 5)])

        highlight = (
            await db_session.execute(select(Highlight).where(Highlight.id == 5))
        ).scalar_one()
        await db_session.delete(highlight)
        await db_session.commit()

        assert await embedding_repository.get_states(ContentType.HIGHLIGHT, [5]) == {}

    async def test_deleting_the_digest_cascades_the_embedding(
        self, embedding_repository: EmbeddingRepository, db_session: AsyncSession
    ) -> None:
        await embedding_repository.upsert_many([_write(ContentType.DIGEST, 3, book_id=7)])

        digest = (
            await db_session.execute(select(ChapterDigest).where(ChapterDigest.id == 3))
        ).scalar_one()
        await db_session.delete(digest)
        await db_session.commit()

        assert await embedding_repository.get_states(ContentType.DIGEST, [3]) == {}

    async def test_deleting_the_book_clears_scope_but_keeps_the_note(
        self, embedding_repository: EmbeddingRepository, db_session: AsyncSession
    ) -> None:
        """book_id is SET NULL: a note outlives its book, so its embedding must too."""
        await embedding_repository.upsert_many([_write(ContentType.NOTE, 42, book_id=7)])

        book = (await db_session.execute(select(Book).where(Book.id == 7))).scalar_one()
        await db_session.delete(book)
        await db_session.commit()

        row = (await db_session.execute(select(EmbeddingORM))).scalar_one_or_none()
        assert row is not None, "the note is still alive, so its embedding must survive"
        assert row.book_id is None, "but the dead book's scope is cleared"


class TestOneContentKeyPerRow:
    async def test_row_naming_two_units_is_rejected(self, db_session: AsyncSession) -> None:
        db_session.add(_row(note_id=5, highlight_id=5))
        with pytest.raises(IntegrityError):
            await db_session.commit()
        await db_session.rollback()

    async def test_row_naming_no_unit_is_rejected(self, db_session: AsyncSession) -> None:
        """Nothing could cascade such a row, and no read could say what it embeds."""
        db_session.add(_row())
        with pytest.raises(IntegrityError):
            await db_session.commit()
        await db_session.rollback()

    @pytest.mark.parametrize(
        "content_key", [{"note_id": 42}, {"highlight_id": 5}, {"digest_id": 3}]
    )
    async def test_a_unit_holds_at_most_one_embedding(
        self, db_session: AsyncSession, content_key: dict[str, int]
    ) -> None:
        db_session.add(_row(**content_key))
        await db_session.commit()

        db_session.add(_row(**content_key))
        with pytest.raises(IntegrityError):
            await db_session.commit()
        await db_session.rollback()
