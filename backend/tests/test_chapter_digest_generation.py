"""Tests for the chapter digest generation endpoint."""

from httpx import AsyncClient

from src.infrastructure.ai.ai_service import MAX_CHAPTER_CONTEXT_CHARS
from src.models import Chapter
from tests.ai_helpers import FakeAgent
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
