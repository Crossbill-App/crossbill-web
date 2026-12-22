"""Tests for discussion session endpoints."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.ai.ai_service import MAX_CHAPTER_CONTEXT_CHARS
from src.models import Chapter
from tests.ai_helpers import FakeAgent, seeded_history, stored_kind
from tests.fakes import FakeChapterContent

DISCUSSION_OPENER = "What do you want to discuss about this chapter?"


class TestCreateDiscussionSession:
    async def test_create_discussion_session_success(
        self,
        client: AsyncClient,
        ai_enabled: None,
        db_session: AsyncSession,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
        discussion_agent: FakeAgent,
    ) -> None:
        chapter_content.text = "The chapter is about testing."

        response = await client.post(f"/api/v1/chapters/{epub_chapter.id}/discussion-sessions")

        assert response.status_code == 201, response.text
        data = response.json()
        assert data["message"] == DISCUSSION_OPENER
        assert await stored_kind(db_session, data["ai_chat_session_id"]) == "discussion"

        # The opener is fixed, not model-generated: no AI round-trip when the discussion starts.
        assert discussion_agent.received_prompts == []

        # The chapter content is seeded into the message history so the assistant
        # can refer to it on the first real message.
        assert "The chapter is about testing." in await seeded_history(
            db_session, data["ai_chat_session_id"]
        )

    async def test_create_discussion_session_caps_over_long_chapter_content(
        self,
        client: AsyncClient,
        ai_enabled: None,
        db_session: AsyncSession,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
    ) -> None:
        """The seed is persisted and replayed with every message, so an uncapped one
        re-sends the whole book with each message the reader writes."""
        chapter_content.text = "x" * (MAX_CHAPTER_CONTEXT_CHARS * 2)

        response = await client.post(f"/api/v1/chapters/{epub_chapter.id}/discussion-sessions")

        assert response.status_code == 201, response.text
        seeded = await seeded_history(db_session, response.json()["ai_chat_session_id"])
        assert "x" * MAX_CHAPTER_CONTEXT_CHARS in seeded
        assert "x" * (MAX_CHAPTER_CONTEXT_CHARS + 1) not in seeded

    async def test_create_discussion_session_chapter_not_found(
        self, client: AsyncClient, ai_enabled: None
    ) -> None:
        response = await client.post("/api/v1/chapters/99999/discussion-sessions")
        assert response.status_code == 404
