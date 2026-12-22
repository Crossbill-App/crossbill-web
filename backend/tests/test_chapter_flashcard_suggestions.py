"""Tests for GET /chapters/{chapter_id}/flashcard_suggestions."""

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.domain.common.value_objects import CharacterOffset
from src.infrastructure.ai.ai_agents import CHAPTER_IDEA_TASK, CHAPTER_TERM_TASK
from src.models import AIUsageRecord, Book, Chapter, ChapterDigest, Highlight, User
from tests.ai_helpers import (
    FakeAgent,
    ScriptedModel,
    flashcard_output,
    tool_call_response,
    user_prompts,
)
from tests.conftest import (
    create_test_book,
    create_test_chapter,
    create_test_flashcard,
    digest_question_rows,
    install_chapter_flashcard_agent,
    plant_highlight,
    plant_note,
)
from tests.fakes import FakeChapterContent

Suggestions = dict[str, list[dict[str, str]]]


async def suggest(client: AsyncClient, chapter: Chapter) -> Suggestions:
    response = await client.get(f"/api/v1/chapters/{chapter.id}/flashcard_suggestions")
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


def numbered(kind: str, count: int) -> list[tuple[str, str]]:
    return [(f"{kind} Q{n}", f"{kind} A{n}") for n in range(1, count + 1)]


def chapter_message(agent: FakeAgent) -> str:
    """The chapter message the term request opened the conversation with."""
    first = agent.received_prompts[0]
    assert first.endswith(f"\n\n{CHAPTER_TERM_TASK}")
    return first.removesuffix(f"\n\n{CHAPTER_TERM_TASK}")


async def highlight_at(
    db: AsyncSession,
    book: Book,
    chapter: Chapter,
    text: str,
    offset: int,
    *,
    deleted: bool = False,
) -> Highlight:
    highlight = await plant_highlight(db, book, text, deleted=deleted, chapter_id=chapter.id)
    highlight.start_offset = CharacterOffset(offset)
    highlight.end_offset = CharacterOffset(offset + 1)
    await db.commit()
    return highlight


async def add_gist(
    db: AsyncSession,
    book: Book,
    chapter: Chapter,
    body: str,
    *,
    kind: str = "gist",
    updated_at: datetime | None = None,
) -> None:
    await plant_note(db, book, "Gist", body, kind=kind, chapters=[chapter], updated_at=updated_at)


async def add_digest(db: AsyncSession, chapter: Chapter, questions: list[dict[str, str]]) -> None:
    db.add(
        ChapterDigest(
            chapter_id=chapter.id,
            summary="A summary.",
            keypoints=["A key point."],
            questions=digest_question_rows(*questions),
            generated_at=datetime.now(UTC),
            ai_model="fake-model",
        )
    )
    await db.commit()


async def test_suggests_from_the_chapter_content_alone_when_it_has_no_digest(
    client: AsyncClient,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    chapter_flashcard_suggestion_agent: FakeAgent,
) -> None:
    chapter_content.text = "Stock starts with bones."

    suggestions = await suggest(client, epub_chapter)

    assert suggestions == {
        "terms": [{"question": "Term Q1", "answer": "Term A1"}],
        "ideas": [
            {"question": "Idea Q1", "answer": "Idea A1"},
            {"question": "Idea Q2", "answer": "Idea A2"},
        ],
    }
    assert chapter_message(chapter_flashcard_suggestion_agent) == (
        "--- CHAPTER CONTENT ---\nStock starts with bones."
    )


async def test_ideas_are_asked_for_in_the_conversation_the_terms_began(
    client: AsyncClient,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    chapter_flashcard_suggestion_agent: FakeAgent,
) -> None:
    chapter_content.text = "Stock starts with bones."

    await suggest(client, epub_chapter)

    term_prompt = f"--- CHAPTER CONTENT ---\nStock starts with bones.\n\n{CHAPTER_TERM_TASK}"
    assert chapter_flashcard_suggestion_agent.received_prompts == [term_prompt, CHAPTER_IDEA_TASK]
    term_history, idea_history = chapter_flashcard_suggestion_agent.received_histories
    assert term_history == []
    assert user_prompts(idea_history) == [term_prompt]


async def test_both_requests_ask_the_provider_to_cache_the_chapter_for_five_minutes(
    client: AsyncClient,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    scripted_model: ScriptedModel,
) -> None:
    scripted_model.responses = [
        tool_call_response("final_result", response=[{"question": "Q?", "answer": "A."}])
    ]

    await suggest(client, epub_chapter)

    assert [
        agent_info.model_request_parameters.cache
        for agent_info in scripted_model.received_agent_infos
    ] == ["5m", "5m"]


async def test_each_kind_is_cut_to_its_first_four_suggestions(
    client: AsyncClient,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_chapter_flashcard_agent(
        monkeypatch, flashcard_output(numbered("Term", 5)), flashcard_output(numbered("Idea", 6))
    )

    suggestions = await suggest(client, epub_chapter)

    assert [s["question"] for s in suggestions["terms"]] == [f"Term Q{n}" for n in range(1, 5)]
    assert [s["question"] for s in suggestions["ideas"]] == [f"Idea Q{n}" for n in range(1, 5)]


async def test_a_chapter_that_teaches_no_terms_gets_ideas_alone(
    client: AsyncClient,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_chapter_flashcard_agent(
        monkeypatch, flashcard_output([]), flashcard_output(numbered("Idea", 1))
    )

    suggestions = await suggest(client, epub_chapter)

    assert suggestions == {"terms": [], "ideas": [{"question": "Idea Q1", "answer": "Idea A1"}]}


async def test_a_failed_idea_request_fails_the_whole_suggestion(
    client: AsyncClient,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_chapter_flashcard_agent(
        monkeypatch, flashcard_output(numbered("Term", 1)), RuntimeError("model down")
    )

    with pytest.raises(RuntimeError, match="model down"):
        await client.get(f"/api/v1/chapters/{epub_chapter.id}/flashcard_suggestions")


async def test_records_usage_against_the_chapter_for_each_request(
    client: AsyncClient,
    db_session: AsyncSession,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    chapter_flashcard_suggestion_agent: FakeAgent,
) -> None:
    await suggest(client, epub_chapter)

    records = (await db_session.execute(select(AIUsageRecord))).scalars().all()
    assert [(r.task_type, r.entity_type, r.entity_id) for r in records] == [
        ("flashcard_suggestions", "chapter", epub_chapter.id)
    ] * 2


async def test_the_prompt_carries_what_the_reader_made_of_the_chapter(
    client: AsyncClient,
    db_session: AsyncSession,
    test_book: Book,
    test_chapter: Chapter,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    chapter_flashcard_suggestion_agent: FakeAgent,
) -> None:
    chapter_content.text = "Stock starts with bones."
    other_chapter = await create_test_chapter(db_session, test_book, "Another chapter")
    later = await highlight_at(db_session, test_book, epub_chapter, "Simmer, never boil.", 9)
    await highlight_at(db_session, test_book, epub_chapter, "Roast the bones first.", 2)
    await highlight_at(db_session, test_book, epub_chapter, "A deleted one.", 1, deleted=True)
    await highlight_at(db_session, test_book, epub_chapter, "Skim as it rises.", 12)
    await highlight_at(db_session, test_book, other_chapter, "Elsewhere.", 0)
    await add_gist(
        db_session,
        test_book,
        epub_chapter,
        "An older gist.",
        updated_at=datetime(2024, 1, 1, tzinfo=UTC),
    )
    await add_gist(db_session, test_book, epub_chapter, "Good stock is slow.")
    await add_gist(db_session, test_book, epub_chapter, "A concept note.", kind="concept")
    await add_gist(db_session, test_book, other_chapter, "Another chapter's gist.")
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

    assert chapter_message(chapter_flashcard_suggestion_agent) == (
        "--- CHAPTER CONTENT ---\nStock starts with bones.\n\n"
        "--- PASSAGES THE READER HIGHLIGHTED ---\n"
        "- Roast the bones first.\n- Simmer, never boil.\n- Skim as it rises.\n\n"
        "--- THE READER'S GIST OF THE CHAPTER ---\nGood stock is slow.\n\n"
        "--- THE READER'S ANSWERS TO COMPREHENSION QUESTIONS ---\nQ: Why roast?\nA: Browning.\n\n"
        "--- EXISTING FLASHCARD QUESTIONS: DO NOT REPEAT OR REPHRASE ---\n"
        "- Suspended chapter card?\n- Highlight card?"
    )


async def test_only_the_first_thirty_highlights_in_reading_order_are_sent(
    client: AsyncClient,
    db_session: AsyncSession,
    test_book: Book,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    chapter_flashcard_suggestion_agent: FakeAgent,
) -> None:
    for offset in reversed(range(31)):
        await highlight_at(db_session, test_book, epub_chapter, f"Passage {offset}.", offset)

    await suggest(client, epub_chapter)

    prompt = chapter_message(chapter_flashcard_suggestion_agent)
    assert "- Passage 29." in prompt
    assert "- Passage 30." not in prompt
    assert prompt.index("- Passage 0.") < prompt.index("- Passage 1.")


async def test_the_chapter_content_is_cut_at_120000_characters(
    client: AsyncClient,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    chapter_flashcard_suggestion_agent: FakeAgent,
) -> None:
    chapter_content.text = "a" * 120_000 + "b"

    await suggest(client, epub_chapter)

    assert chapter_message(chapter_flashcard_suggestion_agent) == (
        "--- CHAPTER CONTENT ---\n" + "a" * 120_000
    )


async def test_another_users_chapter_is_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    other_user: User,
    chapter_content: FakeChapterContent,
    ai_enabled: None,
    chapter_flashcard_suggestion_agent: FakeAgent,
) -> None:
    other_book = await create_test_book(db_session, other_user.id, title="Private Book")
    chapter = await create_test_chapter(db_session, other_book, "Private chapter")

    response = await client.get(f"/api/v1/chapters/{chapter.id}/flashcard_suggestions")

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert chapter_flashcard_suggestion_agent.received_prompts == []
