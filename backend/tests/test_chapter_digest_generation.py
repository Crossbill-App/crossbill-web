"""Tests for the chapter digest generation endpoint."""

from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.ai.ai_service import MAX_CHAPTER_CONTEXT_CHARS
from src.models import Chapter, ChapterDigest, ChapterDigestQuestion
from tests.ai_helpers import FakeAgent, digest_output
from tests.conftest import BAD_REQUEST_BODY
from tests.fakes import FakeChapterContent

LONG_ENOUGH = "A chapter long enough to be worth digesting, twice over at least."


def question_ids(digest: dict[str, Any]) -> list[int]:
    return [q["id"] for q in digest["questions"]]


def question_texts(digest: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(q["question"], q["answer"], q["user_answer"]) for q in digest["questions"]]


@pytest.fixture
def digest_url(ai_enabled: None, epub_chapter: Chapter, chapter_content: FakeChapterContent) -> str:
    """The digest's URL, for a chapter long enough to digest."""
    chapter_content.text = LONG_ENOUGH
    return f"/api/v1/chapters/{epub_chapter.id}/digest"


async def generate(client: AsyncClient, digest_url: str) -> dict[str, Any]:
    response = await client.post(f"{digest_url}/generate")
    assert response.status_code == 201, response.text
    return response.json()


async def answer(client: AsyncClient, digest_url: str, answers: dict[int, str]) -> Response:
    body = [{"question_id": id, "user_answer": text} for id, text in answers.items()]
    return await client.put(f"{digest_url}/answers", json={"answers": body})


class TestGenerateChapterDigest:
    async def test_caps_over_long_chapter_content(
        self,
        client: AsyncClient,
        ai_enabled: None,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
        digest_agent: FakeAgent,
    ) -> None:
        chapter_content.text = "x" * (MAX_CHAPTER_CONTEXT_CHARS * 2)

        response = await client.post(f"/api/v1/chapters/{epub_chapter.id}/digest/generate")

        assert response.status_code == 201, response.text
        assert digest_agent.received_prompts == ["x" * MAX_CHAPTER_CONTEXT_CHARS]

    async def test_refuses_a_chapter_too_short_to_digest(
        self,
        client: AsyncClient,
        ai_enabled: None,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
        digest_agent: FakeAgent,
    ) -> None:
        chapter_content.text = "Too short to say anything about."

        response = await client.post(f"/api/v1/chapters/{epub_chapter.id}/digest/generate")

        assert response.status_code == 400
        assert response.json() == BAD_REQUEST_BODY
        assert digest_agent.received_prompts == []
        stored = await client.get(f"/api/v1/chapters/{epub_chapter.id}/digest")
        assert stored.json() is None

    async def test_regenerating_keeps_the_answered_questions_and_replaces_the_rest(
        self, client: AsyncClient, digest_url: str, digest_agent: FakeAgent
    ) -> None:
        digest_agent.outputs = [
            digest_output(
                summary="First summary.",
                questions=[
                    ("Why?", "Pride."),
                    ("How?", "Slowly."),
                    ("When?", "At night."),
                    ("Who?", "Him."),
                ],
            ),
            digest_output(
                summary="Second summary.",
                questions=[("What follows?", "Ruin."), ("Who?", "He did.")],
            ),
        ]
        first = await generate(client, digest_url)
        why, _, when, who = question_ids(first)
        await answer(client, digest_url, {why: "Vanity.", when: "   ", who: "Raskolnikov."})

        await generate(client, digest_url)

        stored = (await client.get(digest_url)).json()
        assert stored["id"] == first["id"]
        assert stored["summary"] == "Second summary."
        assert question_texts(stored) == [
            ("Why?", "Pride.", "Vanity."),
            ("Who?", "Him.", "Raskolnikov."),
            ("What follows?", "Ruin.", ""),
        ]
        kept_why, kept_who, follows = question_ids(stored)
        assert (kept_why, kept_who) == (why, who)
        assert follows not in question_ids(first)

    async def test_regenerating_dates_the_new_questions_and_keeps_the_answered_ones_dates(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        digest_url: str,
        digest_agent: FakeAgent,
    ) -> None:
        digest_agent.outputs = [
            digest_output(questions=[("Why?", "Pride."), ("How?", "Slowly.")]),
            digest_output(questions=[("What follows?", "Ruin.")]),
        ]
        why, _ = question_ids(await generate(client, digest_url))
        await answer(client, digest_url, {why: "Vanity."})

        await generate(client, digest_url)

        regenerated_at = await db_session.scalar(select(ChapterDigest.generated_at))
        rows = (
            await db_session.execute(
                select(
                    ChapterDigestQuestion.question,
                    ChapterDigestQuestion.created_at,
                    ChapterDigestQuestion.answered_at,
                ).order_by(ChapterDigestQuestion.position)
            )
        ).all()
        (why_text, why_created, why_answered), (follows, follows_created, follows_answered) = rows
        assert (why_text, follows) == ("Why?", "What follows?")
        assert why_created < why_answered < regenerated_at
        assert follows_created == regenerated_at
        assert follows_answered is None


class TestAnswerDigestQuestions:
    async def test_answers_the_question_with_the_given_id(
        self, client: AsyncClient, digest_url: str, digest_agent: FakeAgent
    ) -> None:
        digest_agent.outputs = [digest_output(questions=[("Why?", "Pride."), ("How?", "Slowly.")])]
        _, how = question_ids(await generate(client, digest_url))

        response = await answer(client, digest_url, {how: "Step by step."})

        assert response.status_code == 200, response.text
        stored = (await client.get(digest_url)).json()
        assert question_texts(stored) == [
            ("Why?", "Pride.", ""),
            ("How?", "Slowly.", "Step by step."),
        ]

    async def test_refuses_an_answer_to_a_question_regeneration_replaced(
        self, client: AsyncClient, digest_url: str, digest_agent: FakeAgent
    ) -> None:
        digest_agent.outputs = [
            digest_output(questions=[("Why?", "Pride."), ("How?", "Slowly.")]),
            digest_output(questions=[("What follows?", "Ruin.")]),
        ]
        why, how = question_ids(await generate(client, digest_url))
        await answer(client, digest_url, {why: "Vanity."})
        await generate(client, digest_url)

        response = await answer(client, digest_url, {why: "Envy.", how: "Step by step."})

        assert response.status_code == 404
        stored = (await client.get(digest_url)).json()
        assert question_texts(stored) == [
            ("Why?", "Pride.", "Vanity."),
            ("What follows?", "Ruin.", ""),
        ]
