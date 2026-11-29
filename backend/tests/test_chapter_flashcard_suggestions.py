"""Tests for GET /chapters/{chapter_id}/flashcard_suggestions."""

from datetime import UTC, datetime

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.models import Book, Chapter, ChapterDigest, Highlight, Note, User
from tests.ai_helpers import FakeAgent
from tests.conftest import (
    create_test_book,
    create_test_chapter,
    create_test_flashcard,
    create_test_highlight,
)
from tests.fakes import FakeTextExtraction


async def suggest(client: AsyncClient, chapter: Chapter) -> list[dict[str, str]]:
    response = await client.get(f"/api/v1/chapters/{chapter.id}/flashcard_suggestions")
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()["items"]


async def highlight_at(
    db: AsyncSession,
    book: Book,
    chapter: Chapter,
    text: str,
    position: int | None,
    *,
    deleted: bool = False,
) -> Highlight:
    highlight = await create_test_highlight(
        db,
        book,
        book.user_id,
        text=text,
        datetime_str="2024-01-15 14:30:22",
        chapter_id=chapter.id,
        deleted_at=datetime.now(UTC) if deleted else None,
    )
    highlight.position = None if position is None else [position, 0]
    await db.commit()
    return highlight


async def add_note(
    db: AsyncSession,
    book: Book,
    chapter: Chapter,
    body: str,
    kind: str = "gist",
    updated_at: datetime | None = None,
) -> None:
    db.add(
        Note(
            user_id=book.user_id,
            title="Gist",
            body=body,
            kind=kind,
            books=[book],
            chapters=[chapter],
            updated_at=updated_at or datetime.now(UTC),
        )
    )
    await db.commit()


async def add_digest(db: AsyncSession, chapter: Chapter, questions: list[dict[str, str]]) -> None:
    db.add(
        ChapterDigest(
            chapter_id=chapter.id,
            summary="A summary.",
            keypoints=["A key point."],
            questions=questions,
            generated_at=datetime.now(UTC),
            ai_model="fake-model",
        )
    )
    await db.commit()


async def test_suggests_from_the_chapter_text_alone_when_it_has_no_digest(
    client: AsyncClient,
    epub_chapter: Chapter,
    chapter_text: FakeTextExtraction,
    ai_enabled: None,
    chapter_flashcard_agent: FakeAgent,
) -> None:
    chapter_text.text = "Stock starts with bones."

    items = await suggest(client, epub_chapter)

    assert items == [
        {"question": "Q1", "answer": "A1"},
        {"question": "Q2", "answer": "A2"},
        {"question": "Q3", "answer": "A3"},
    ]
    assert chapter_flashcard_agent.received_prompts == [
        "--- CHAPTER TEXT ---\nStock starts with bones."
    ]


async def test_the_prompt_carries_what_the_reader_made_of_the_chapter(
    client: AsyncClient,
    db_session: AsyncSession,
    test_book: Book,
    test_chapter: Chapter,
    epub_chapter: Chapter,
    chapter_text: FakeTextExtraction,
    ai_enabled: None,
    chapter_flashcard_agent: FakeAgent,
) -> None:
    chapter_text.text = "Stock starts with bones."
    other_chapter = await create_test_chapter(db_session, test_book, "Another chapter")
    later = await highlight_at(db_session, test_book, epub_chapter, "Simmer, never boil.", 9)
    await highlight_at(db_session, test_book, epub_chapter, "Roast the bones first.", 2)
    await highlight_at(db_session, test_book, epub_chapter, "A deleted one.", 1, deleted=True)
    await highlight_at(db_session, test_book, epub_chapter, "No position.", None)
    await highlight_at(db_session, test_book, other_chapter, "Elsewhere.", 0)
    await add_note(
        db_session,
        test_book,
        epub_chapter,
        "An older gist.",
        updated_at=datetime(2024, 1, 1, tzinfo=UTC),
    )
    await add_note(db_session, test_book, epub_chapter, "Good stock is slow.")
    await add_note(db_session, test_book, epub_chapter, "A concept note.", kind="concept")
    await add_note(db_session, test_book, other_chapter, "Another chapter's gist.")
    await add_digest(
        db_session,
        test_chapter,
        [{"question": "Elsewhere?", "answer": "No.", "user_answer": "Not this chapter."}],
    )
    await add_digest(
        db_session,
        epub_chapter,
        [
            {"question": "Why roast?", "answer": "Flavour.", "user_answer": "Browning."},
            {"question": "Unanswered?", "answer": "Yes.", "user_answer": ""},
        ],
    )
    await create_test_flashcard(
        db_session,
        test_book,
        "Suspended chapter card?",
        chapter_id=epub_chapter.id,
        status="suspended",
    )
    await create_test_flashcard(db_session, test_book, "Highlight card?", highlight_id=later.id)
    await create_test_flashcard(
        db_session, test_book, "Other chapter card?", chapter_id=other_chapter.id
    )

    await suggest(client, epub_chapter)

    assert chapter_flashcard_agent.received_prompts == [
        "--- CHAPTER TEXT ---\nStock starts with bones.\n\n"
        "--- PASSAGES THE READER HIGHLIGHTED ---\n"
        "- Roast the bones first.\n- Simmer, never boil.\n- No position.\n\n"
        "--- THE READER'S GIST OF THE CHAPTER ---\nGood stock is slow.\n\n"
        "--- THE READER'S ANSWERS TO COMPREHENSION QUESTIONS ---\nQ: Why roast?\nA: Browning.\n\n"
        "--- EXISTING FLASHCARD QUESTIONS: DO NOT REPEAT OR REPHRASE ---\n"
        "- Suspended chapter card?\n- Highlight card?"
    ]


async def test_only_the_first_thirty_highlights_in_reading_order_are_sent(
    client: AsyncClient,
    db_session: AsyncSession,
    test_book: Book,
    epub_chapter: Chapter,
    chapter_text: FakeTextExtraction,
    ai_enabled: None,
    chapter_flashcard_agent: FakeAgent,
) -> None:
    for position in reversed(range(31)):
        await highlight_at(db_session, test_book, epub_chapter, f"Passage {position}.", position)

    await suggest(client, epub_chapter)

    [prompt] = chapter_flashcard_agent.received_prompts
    assert "- Passage 29." in prompt
    assert "- Passage 30." not in prompt
    assert prompt.index("- Passage 0.") < prompt.index("- Passage 1.")


async def test_the_chapter_text_is_cut_at_120000_characters(
    client: AsyncClient,
    epub_chapter: Chapter,
    chapter_text: FakeTextExtraction,
    ai_enabled: None,
    chapter_flashcard_agent: FakeAgent,
) -> None:
    chapter_text.text = "a" * 120_000 + "b"

    await suggest(client, epub_chapter)

    [prompt] = chapter_flashcard_agent.received_prompts
    assert prompt == "--- CHAPTER TEXT ---\n" + "a" * 120_000


async def test_another_users_chapter_is_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    other_user: User,
    chapter_text: FakeTextExtraction,
    ai_enabled: None,
    chapter_flashcard_agent: FakeAgent,
) -> None:
    other_book = await create_test_book(db_session, other_user.id, title="Private Book")
    chapter = await create_test_chapter(db_session, other_book, "Private chapter")

    response = await client.get(f"/api/v1/chapters/{chapter.id}/flashcard_suggestions")

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert chapter_flashcard_agent.received_prompts == []
