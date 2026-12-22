"""Tests for quiz session endpoints."""

import re

from httpx import AsyncClient
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo
from pydantic_core import to_jsonable_python
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.ai.ai_service import MAX_CHAPTER_CONTEXT_CHARS
from src.models import AIChatSession as AIChatSessionModel
from src.models import Chapter, User
from tests.ai_helpers import (
    FakeAgent,
    ScriptedModel,
    stored_kind,
    text_response,
    user_prompts,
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


UNFILLED_PLACEHOLDER = re.compile(r"\{\w*\}")

#: As stored for a quiz whose instructions still held the placeholder itself.
HISTORY_WITH_AN_UNFILLED_TOTAL = to_jsonable_python(
    [
        ModelRequest(
            parts=[UserPromptPart(content="Ask 5 questions total.")],
            instructions="Prefix question N with **Question N/{total}:**.",
        ),
        ModelResponse(parts=[TextPart(content="**Question 1/5:** What is a gate?")]),
    ]
)


def instructions(agent_info: AgentInfo) -> str:
    return agent_info.instructions or ""


CHAPTER_TOOLS = {"read_chapter_material", "draft_flashcards", "draft_note"}


def named_tools(agent_info: AgentInfo) -> set[str]:
    """The tools the instructions tell the model about."""
    return {tool for tool in CHAPTER_TOOLS if tool in instructions(agent_info)}


async def start_quiz_and_answer(
    client: AsyncClient, chapter: Chapter, scripted_model: ScriptedModel
) -> None:
    scripted_model.responses = [text_response("**Question 1/5:** What is a gate?")]

    started = await client.post(f"/api/v1/chapters/{chapter.id}/quiz-sessions")
    assert started.status_code == 201, started.text
    answered = await client.post(
        f"/api/v1/ai-chat-sessions/{started.json()['ai_chat_session_id']}/messages",
        json={"message": "A way in."},
    )
    assert answered.status_code == 200, answered.text


class TestQuizTools:
    async def test_only_a_quiz_that_has_started_offers_the_model_tools(
        self,
        client: AsyncClient,
        ai_enabled: None,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
        scripted_model: ScriptedModel,
    ) -> None:
        await start_quiz_and_answer(client, epub_chapter, scripted_model)

        at_start, afterwards = scripted_model.received_agent_infos
        assert at_start.function_tools == []
        assert named_tools(at_start) == set()
        assert {tool.name for tool in afterwards.function_tools} == CHAPTER_TOOLS
        assert named_tools(afterwards) == CHAPTER_TOOLS


class TestQuizCaching:
    async def test_only_a_quiz_that_has_started_is_cached(
        self,
        client: AsyncClient,
        ai_enabled: None,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
        scripted_model: ScriptedModel,
    ) -> None:
        await start_quiz_and_answer(client, epub_chapter, scripted_model)

        at_start, afterwards = scripted_model.received_agent_infos
        assert at_start.model_request_parameters.cache is False
        assert afterwards.model_request_parameters.cache == "5m"


class TestQuizQuestionTotal:
    async def test_the_model_is_told_the_total_at_the_start_and_afterwards(
        self,
        client: AsyncClient,
        ai_enabled: None,
        epub_chapter: Chapter,
        chapter_content: FakeChapterContent,
        scripted_model: ScriptedModel,
    ) -> None:
        await start_quiz_and_answer(client, epub_chapter, scripted_model)

        at_start, afterwards = map(instructions, scripted_model.received_agent_infos)
        assert "**Question N/5:**" in at_start
        assert "**Question N/5:**" in afterwards
        assert UNFILLED_PLACEHOLDER.findall(at_start + afterwards) == []
        [first_prompt, _] = user_prompts(scripted_model.received_conversations[-1])
        assert "Ask 5 questions total." in first_prompt

    async def test_a_quiz_started_with_an_unfilled_total_continues_with_the_total(
        self,
        client: AsyncClient,
        ai_enabled: None,
        db_session: AsyncSession,
        test_user: User,
        epub_chapter: Chapter,
        scripted_model: ScriptedModel,
    ) -> None:
        quiz = AIChatSessionModel(
            user_id=test_user.id,
            chapter_id=epub_chapter.id,
            session_type="quiz",
            message_history=HISTORY_WITH_AN_UNFILLED_TOTAL,
        )
        db_session.add(quiz)
        await db_session.commit()
        scripted_model.responses = [text_response("Right. **Question 2/5:** Who built it?")]

        response = await client.post(
            f"/api/v1/ai-chat-sessions/{quiz.id}/messages", json={"message": "A way in."}
        )

        assert response.status_code == 200, response.text
        assert response.json()["message"] == "Right. **Question 2/5:** Who built it?"
        [conversation] = scripted_model.received_conversations
        assert user_prompts(conversation) == ["Ask 5 questions total.", "A way in."]
        [continued] = map(instructions, scripted_model.received_agent_infos)
        assert "**Question N/5:**" in continued
        assert UNFILLED_PLACEHOLDER.findall(continued) == []
