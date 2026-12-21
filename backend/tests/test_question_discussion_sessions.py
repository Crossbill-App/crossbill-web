"""Tests for starting a question discussion about a Chapter Digest question."""

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.ai.ai_service import MAX_CHAPTER_CONTEXT_CHARS
from src.models import AIChatSession as AIChatSessionModel
from src.models import Chapter, User
from src.models import ChapterDigest as ChapterDigestORM
from tests.ai_helpers import FakeAgent, seeded_history, stored_kind
from tests.conftest import create_test_book, create_test_chapter, digest_question_rows
from tests.fakes import FakeChapterContent

QUESTION_DISCUSSION_OPENER = "What would you like to discuss about this question?"

QUESTION = "What makes attention a filter?"
REFERENCE_ANSWER = "It selects what reaches working memory."
USER_ANSWER = "It gates what is kept."


async def digest_question_id(db_session: AsyncSession, chapter: Chapter, user_answer: str) -> int:
    """Give ``chapter`` a digest whose one question the user answered with ``user_answer``."""
    digest = ChapterDigestORM(
        chapter_id=chapter.id,
        summary="Attention decides what is remembered.",
        keypoints=["Attention is selective"],
        questions=digest_question_rows(
            {"question": QUESTION, "answer": REFERENCE_ANSWER, "user_answer": user_answer}
        ),
        generated_at=datetime(2026, 7, 1, tzinfo=UTC),
        ai_model="test-model",
    )
    db_session.add(digest)
    await db_session.commit()
    await db_session.refresh(digest, ["questions"])
    return digest.questions[0].id


async def start(client: AsyncClient, question_id: int) -> tuple[int, dict[str, object]]:
    response = await client.post(f"/api/v1/digest-questions/{question_id}/discussion-sessions")
    return response.status_code, response.json()


async def test_starts_without_a_model_call_and_answers_with_the_seeded_question_and_answer(
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    question_discussion_agent: FakeAgent,
) -> None:
    chapter_content.text = "The chapter is about attention."
    question_id = await digest_question_id(db_session, epub_chapter, USER_ANSWER)

    status, data = await start(client, question_id)

    assert status == 201, data
    ai_chat_session_id = data.pop("ai_chat_session_id")
    assert data == {
        "message": QUESTION_DISCUSSION_OPENER,
        "question": QUESTION,
        "user_answer": USER_ANSWER,
    }
    assert question_discussion_agent.received_prompts == []
    assert isinstance(ai_chat_session_id, int)
    assert await stored_kind(db_session, ai_chat_session_id) == "question_discussion"
    stored = await db_session.get(AIChatSessionModel, ai_chat_session_id)
    assert stored is not None
    assert stored.chapter_id == epub_chapter.id


async def test_seeds_the_chapter_text_the_question_and_both_answers(
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
) -> None:
    chapter_content.text = "The chapter is about attention."
    question_id = await digest_question_id(db_session, epub_chapter, USER_ANSWER)

    _, data = await start(client, question_id)

    seeded = await seeded_history(db_session, int(str(data["ai_chat_session_id"])))
    for material in (
        "The chapter is about attention.",
        QUESTION,
        USER_ANSWER,
        REFERENCE_ANSWER,
        QUESTION_DISCUSSION_OPENER,
    ):
        assert material in seeded
    assert "REFERENCE ANSWER" in seeded


async def test_caps_over_long_chapter_content(
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
) -> None:
    chapter_content.text = "x" * (MAX_CHAPTER_CONTEXT_CHARS * 2)
    question_id = await digest_question_id(db_session, epub_chapter, USER_ANSWER)

    _, data = await start(client, question_id)

    seeded = await seeded_history(db_session, int(str(data["ai_chat_session_id"])))
    assert "x" * MAX_CHAPTER_CONTEXT_CHARS in seeded
    assert "x" * (MAX_CHAPTER_CONTEXT_CHARS + 1) not in seeded


async def test_the_first_message_reaches_the_question_discussion_agent_with_the_seed(
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
    question_discussion_agent: FakeAgent,
) -> None:
    chapter_content.text = "The chapter is about attention."
    question_id = await digest_question_id(db_session, epub_chapter, USER_ANSWER)
    _, data = await start(client, question_id)

    response = await client.post(
        f"/api/v1/ai-chat-sessions/{data['ai_chat_session_id']}/messages",
        json={"message": "Assess my answer against the chapter."},
    )

    assert response.status_code == 200, response.text
    assert response.json()["message"] == "Your answer names the gate."
    assert question_discussion_agent.received_prompts == ["Assess my answer against the chapter."]
    [history] = question_discussion_agent.received_histories
    assert USER_ANSWER in str(history)


@pytest.mark.parametrize("blank_answer", ["", "  \n "])
async def test_refuses_an_unanswered_question(
    blank_answer: str,
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    epub_chapter: Chapter,
    chapter_content: FakeChapterContent,
) -> None:
    question_id = await digest_question_id(db_session, epub_chapter, blank_answer)

    status, _ = await start(client, question_id)

    assert status == 409


async def test_unknown_question_is_not_found(client: AsyncClient, ai_enabled: None) -> None:
    status, _ = await start(client, 99999)

    assert status == 404


@pytest.mark.parametrize("their_answer", [USER_ANSWER, ""])
async def test_another_users_question_is_not_found_answered_or_not(
    their_answer: str,
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    other_user: User,
    chapter_content: FakeChapterContent,
) -> None:
    their_book = await create_test_book(db_session, user_id=other_user.id, title="Their Book")
    their_chapter = await create_test_chapter(db_session, their_book, "Their Chapter")
    question_id = await digest_question_id(db_session, their_chapter, their_answer)

    status, _ = await start(client, question_id)

    assert status == 404
