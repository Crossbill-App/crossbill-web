"""Tests for sending a message to an AI Chat Session of any kind."""

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.learning.entities.ai_chat_session import AIChatSessionKind
from src.models import AIChatSession as AIChatSessionModel
from src.models import AIUsageRecord, Chapter, User
from tests.ai_helpers import FakeAgent, seeded_history

AGENT_FIXTURES: dict[AIChatSessionKind, str] = {
    AIChatSessionKind.QUIZ: "quiz_agent",
    AIChatSessionKind.DISCUSSION: "discussion_agent",
    AIChatSessionKind.QUESTION_DISCUSSION: "question_discussion_agent",
}


async def stored_ai_chat_session(
    db_session: AsyncSession, chapter: Chapter, kind: AIChatSessionKind, user_id: int
) -> AIChatSessionModel:
    ai_chat_session = AIChatSessionModel(
        user_id=user_id, chapter_id=chapter.id, session_type=kind.value, message_history=[]
    )
    db_session.add(ai_chat_session)
    await db_session.commit()
    await db_session.refresh(ai_chat_session)
    return ai_chat_session


async def send(client: AsyncClient, ai_chat_session_id: int, message: str) -> Response:
    return await client.post(
        f"/api/v1/ai-chat-sessions/{ai_chat_session_id}/messages", json={"message": message}
    )


@pytest.mark.parametrize("kind", list(AIChatSessionKind))
async def test_each_kind_is_answered_by_its_own_agent(
    kind: AIChatSessionKind,
    request: pytest.FixtureRequest,
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    test_user: User,
    test_chapter: Chapter,
) -> None:
    agents: dict[AIChatSessionKind, FakeAgent] = {
        agent_kind: request.getfixturevalue(fixture)
        for agent_kind, fixture in AGENT_FIXTURES.items()
    }
    for agent_kind, agent in agents.items():
        agent.outputs = [f"The {agent_kind} agent answers."]
    ai_chat_session = await stored_ai_chat_session(db_session, test_chapter, kind, test_user.id)

    response = await send(client, ai_chat_session.id, "Let's talk about the main theme")

    assert response.status_code == 200, response.text
    assert response.json()["message"] == f"The {kind} agent answers."
    assert {k: agent.received_prompts for k, agent in agents.items()} == {
        k: ["Let's talk about the main theme"] if k == kind else [] for k in agents
    }
    assert "Let's talk about the main theme" in await seeded_history(db_session, ai_chat_session.id)
    record = (await db_session.execute(select(AIUsageRecord))).scalar_one()
    assert (record.task_type, record.entity_type, record.entity_id) == (
        kind.value,
        "chapter",
        test_chapter.id,
    )


async def test_another_users_ai_chat_session_is_not_found(
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    other_user: User,
    test_chapter: Chapter,
    discussion_agent: FakeAgent,
) -> None:
    theirs = await stored_ai_chat_session(
        db_session, test_chapter, AIChatSessionKind.DISCUSSION, other_user.id
    )

    assert (await send(client, theirs.id, "Hi")).status_code == 404
    assert discussion_agent.received_prompts == []


async def test_unknown_ai_chat_session_is_not_found(client: AsyncClient, ai_enabled: None) -> None:
    assert (await send(client, 99999, "Hi")).status_code == 404


async def test_empty_message_is_rejected(client: AsyncClient, ai_enabled: None) -> None:
    assert (await send(client, 1, "")).status_code == 422
