"""Tests for quiz session endpoints."""

from httpx import AsyncClient
from pydantic_ai.models.function import AgentInfo
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.ai.ai_service import MAX_CHAPTER_CONTEXT_CHARS
from src.models import Chapter
from tests.ai_helpers import (
    FakeAgent,
    ScriptedModel,
    stored_kind,
    text_response,
)
from tests.fakes import FakeChapterContent


class TestCreateQuizSession:
    async def test_create_quiz_session_success(
        self,
        client: AsyncClient,
        ai_enabled: None,
        db_session: AsyncSession,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
        quiz_start_agent: FakeAgent,
    ) -> None:
        chapter_content.text = "Chapter content here"

        response = await client.post(f"/api/v1/chapters/{epub_chapter.id}/quiz-sessions")

        assert response.status_code == 201, response.text
        data = response.json()
        assert "Question 1/5" in data["message"]
        assert await stored_kind(db_session, data["ai_chat_session_id"]) == "quiz"

    async def test_create_quiz_session_caps_over_long_chapter_content(
        self,
        client: AsyncClient,
        ai_enabled: None,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
        quiz_start_agent: FakeAgent,
    ) -> None:
        chapter_content.text = "x" * (MAX_CHAPTER_CONTEXT_CHARS * 2)

        response = await client.post(f"/api/v1/chapters/{epub_chapter.id}/quiz-sessions")

        assert response.status_code == 201, response.text
        # The cap applies to the chapter content, not to the whole prompt, which
        # also carries the fixed instruction text around it -- so assert on the
        # content rather than on a prompt length that moves with the wording.
        [prompt] = quiz_start_agent.received_prompts
        assert "x" * MAX_CHAPTER_CONTEXT_CHARS in prompt
        assert "x" * (MAX_CHAPTER_CONTEXT_CHARS + 1) not in prompt

    async def test_create_quiz_session_chapter_not_found(
        self, client: AsyncClient, ai_enabled: None
    ) -> None:
        response = await client.post("/api/v1/chapters/99999/quiz-sessions")
        assert response.status_code == 404


CHAPTER_TOOLS = {"read_chapter_material", "draft_flashcards", "draft_note"}


def named_tools(agent_info: AgentInfo) -> set[str]:
    """The tools the instructions tell the model about."""
    return {tool for tool in CHAPTER_TOOLS if tool in (agent_info.instructions or "")}


class TestQuizTools:
    async def test_only_a_quiz_that_has_started_offers_the_model_tools(
        self,
        client: AsyncClient,
        ai_enabled: None,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
        scripted_model: ScriptedModel,
    ) -> None:
        scripted_model.responses = [text_response("**Question 1/5:** What is a gate?")]

        started = await client.post(f"/api/v1/chapters/{epub_chapter.id}/quiz-sessions")
        assert started.status_code == 201, started.text
        answered = await client.post(
            f"/api/v1/ai-chat-sessions/{started.json()['ai_chat_session_id']}/messages",
            json={"message": "A way in."},
        )
        assert answered.status_code == 200, answered.text

        at_start, afterwards = scripted_model.received_agent_infos
        assert at_start.function_tools == []
        assert named_tools(at_start) == set()
        assert {tool.name for tool in afterwards.function_tools} == CHAPTER_TOOLS
        assert named_tools(afterwards) == CHAPTER_TOOLS
