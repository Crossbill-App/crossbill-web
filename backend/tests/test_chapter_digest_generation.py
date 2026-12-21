"""Tests for the chapter digest generation endpoint."""

from httpx import AsyncClient

from src.infrastructure.ai.ai_service import MAX_CHAPTER_CONTEXT_CHARS
from src.models import Chapter
from tests.ai_helpers import FakeAgent, digest_output
from tests.conftest import BAD_REQUEST_BODY
from tests.fakes import FakeChapterContent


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
        self,
        client: AsyncClient,
        ai_enabled: None,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
        digest_agent: FakeAgent,
    ) -> None:
        chapter_content.text = "A chapter long enough to be worth digesting, twice over at least."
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
        url = f"/api/v1/chapters/{epub_chapter.id}/digest"
        first = (await client.post(f"{url}/generate")).json()
        answers = [
            {"question_index": 0, "user_answer": "Vanity."},
            {"question_index": 2, "user_answer": "   "},
            {"question_index": 3, "user_answer": "Raskolnikov."},
        ]
        await client.put(f"{url}/answers", json={"answers": answers})

        response = await client.post(f"{url}/generate")

        assert response.status_code == 201, response.text
        stored = (await client.get(url)).json()
        assert stored["id"] == first["id"]
        assert stored["summary"] == "Second summary."
        assert stored["questions"] == [
            {"question": "Why?", "answer": "Pride.", "user_answer": "Vanity."},
            {"question": "Who?", "answer": "Him.", "user_answer": "Raskolnikov."},
            {"question": "What follows?", "answer": "Ruin.", "user_answer": ""},
        ]
