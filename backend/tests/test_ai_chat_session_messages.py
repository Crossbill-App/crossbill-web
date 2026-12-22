"""Tests for sending a message to an AI Chat Session of any kind."""

import pytest
from httpx import AsyncClient, Response
from pydantic_ai import ModelHTTPError
from pydantic_ai.messages import ModelResponse, ToolReturnPart
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from src.domain.learning.entities.ai_chat_session import AIChatSessionKind
from src.models import AIChatSession as AIChatSessionModel
from src.models import AIUsageRecord, Book, Chapter, Flashcard, User
from tests.ai_helpers import (
    FAKE_MODEL_NAME,
    SCRIPTED_INPUT_TOKENS,
    SCRIPTED_OUTPUT_TOKENS,
    FakeAgent,
    ScriptedModel,
    seeded_history,
    text_response,
    tool_call_response,
    user_prompts,
)

AGENT_FIXTURES: dict[AIChatSessionKind, str] = {
    AIChatSessionKind.QUIZ: "quiz_agent",
    AIChatSessionKind.DISCUSSION: "discussion_agent",
    AIChatSessionKind.QUESTION_DISCUSSION: "question_discussion_agent",
}

DISCUSSION_KINDS = [AIChatSessionKind.DISCUSSION, AIChatSessionKind.QUESTION_DISCUSSION]


def draft_flashcards(*flashcards: tuple[str, str]) -> ModelResponse:
    return tool_call_response(
        "draft_flashcards", flashcards=[{"question": q, "answer": a} for q, a in flashcards]
    )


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


@pytest.fixture
async def discussion_id(
    ai_enabled: None, db_session: AsyncSession, test_user: User, test_chapter: Chapter
) -> int:
    discussion = await stored_ai_chat_session(
        db_session, test_chapter, AIChatSessionKind.DISCUSSION, test_user.id
    )
    return discussion.id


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


@pytest.mark.parametrize("kind", DISCUSSION_KINDS)
async def test_flashcards_asked_for_come_with_the_reply_and_are_stored_only_when_saved(
    kind: AIChatSessionKind,
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    test_user: User,
    test_book: Book,
    test_chapter: Chapter,
    scripted_model: ScriptedModel,
) -> None:
    ai_chat_session = await stored_ai_chat_session(db_session, test_chapter, kind, test_user.id)
    scripted_model.responses = [
        draft_flashcards((" What is a gate? ", "A way in."), ("Why close it?", "To keep sheep.\n")),
        text_response("Here are two flashcards."),
    ]

    response = await send(client, ai_chat_session.id, "Make flashcards of that")

    assert response.status_code == 200, response.text
    assert response.json() == {
        "message": "Here are two flashcards.",
        "flashcard_suggestions": [
            {"question": "What is a gate?", "answer": "A way in."},
            {"question": "Why close it?", "answer": "To keep sheep."},
        ],
    }
    assert (await db_session.execute(select(Flashcard))).scalars().all() == []

    for suggestion in response.json()["flashcard_suggestions"]:
        saved = await client.post(
            f"/api/v1/books/{test_book.id}/flashcards",
            json={**suggestion, "chapter_id": test_chapter.id, "origin": "generated"},
        )
        assert saved.status_code == 201, saved.text


@pytest.mark.parametrize(
    "unsavable",
    [
        pytest.param([("Kept out?", "Yes."), (" ", "Blank question.")], id="blank question"),
        pytest.param([("Kept out?", "Yes."), ("Blank answer?", "")], id="blank answer"),
        pytest.param([], id="no flashcards"),
    ],
)
async def test_flashcards_that_could_not_be_saved_go_back_to_the_model(
    unsavable: list[tuple[str, str]],
    client: AsyncClient,
    discussion_id: int,
    scripted_model: ScriptedModel,
) -> None:
    scripted_model.responses = [
        draft_flashcards(*unsavable),
        draft_flashcards(*unsavable),
        draft_flashcards(("What is a gate?", "A way in.")),
        text_response("Here is one."),
    ]

    response = await send(client, discussion_id, "Make a flashcard")

    assert response.status_code == 200, response.text
    assert response.json()["flashcard_suggestions"] == [
        {"question": "What is a gate?", "answer": "A way in."}
    ]
    _, after_unsavable, *_ = scripted_model.received_conversations
    [returned] = after_unsavable[-1].parts
    assert isinstance(returned, ToolReturnPart)
    assert returned.outcome == "retried"


async def test_flashcards_suggested_without_a_reply_text_are_kept(
    client: AsyncClient, discussion_id: int, scripted_model: ScriptedModel
) -> None:
    scripted_model.responses = [
        draft_flashcards(("What is a gate?", "A way in.")),
        text_response(""),
        text_response("Gladly."),
    ]

    response = await send(client, discussion_id, "Make a flashcard")

    assert response.json() == {
        "message": "",
        "flashcard_suggestions": [{"question": "What is a gate?", "answer": "A way in."}],
    }
    assert (await send(client, discussion_id, "Tell me more")).json()["message"] == "Gladly."


async def test_an_empty_reply_without_suggestions_is_asked_for_again(
    client: AsyncClient, discussion_id: int, scripted_model: ScriptedModel
) -> None:
    scripted_model.responses = [text_response(""), text_response("Gladly.")]

    response = await send(client, discussion_id, "Tell me more")

    assert response.json() == {"message": "Gladly.", "flashcard_suggestions": []}


async def test_the_conversation_continues_after_flashcards_were_suggested(
    client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    scripted_model: ScriptedModel,
) -> None:
    scripted_model.responses = [
        draft_flashcards(("What is a gate?", "A way in.")),
        text_response("Here is one."),
        text_response("Gladly."),
    ]
    await send(client, discussion_id, "Make a flashcard")
    db_session.expire_all()

    response = await send(client, discussion_id, "Tell me more")

    assert response.json() == {"message": "Gladly.", "flashcard_suggestions": []}
    *_, conversation = scripted_model.received_conversations
    assert user_prompts(conversation) == ["Make a flashcard", "Tell me more"]
    assert [part.part_kind for message in conversation for part in message.parts] == [
        "user-prompt",
        "tool-call",
        "tool-return",
        "text",
        "user-prompt",
    ]


@pytest.mark.parametrize(
    ("last_response", "model_requests", "answered_requests", "cause"),
    [
        pytest.param(
            draft_flashcards(("Again?", "Again.")), 6, 6, "request_limit of 6", id="request cap"
        ),
        pytest.param(
            ModelHTTPError(400, FAKE_MODEL_NAME, {"error": "tools are not supported"}),
            2,
            1,
            "tools are not supported",
            id="provider rejection",
        ),
    ],
)
async def test_a_failed_run_answers_an_error_and_leaves_the_history_unchanged(
    last_response: ModelResponse | Exception,
    model_requests: int,
    answered_requests: int,
    cause: str,
    failing_client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    scripted_model: ScriptedModel,
) -> None:
    scripted_model.responses = [text_response("Hello.")]
    await send(failing_client, discussion_id, "Hi")
    history = await seeded_history(db_session, discussion_id)
    scripted_model.received_conversations.clear()
    scripted_model.responses = [draft_flashcards(("Once?", "Once.")), last_response]

    with capture_logs() as logs:
        response = await send(failing_client, discussion_id, "Make flashcards")

    assert response.status_code == 500
    assert response.json()["error"] == "internal_error"
    assert len(scripted_model.received_conversations) == model_requests
    [error] = [log for log in logs if log["log_level"] == "error"]
    assert cause in error["message"]
    db_session.expire_all()
    assert await seeded_history(db_session, discussion_id) == history
    _, failed_run = (
        (await db_session.execute(select(AIUsageRecord).order_by(AIUsageRecord.id))).scalars().all()
    )
    assert failed_run.model_name == FAKE_MODEL_NAME
    assert (failed_run.input_tokens, failed_run.output_tokens) == (
        answered_requests * SCRIPTED_INPUT_TOKENS,
        answered_requests * SCRIPTED_OUTPUT_TOKENS,
    )


async def test_a_run_the_provider_never_answered_records_no_usage(
    failing_client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    scripted_model: ScriptedModel,
) -> None:
    scripted_model.responses = [ModelHTTPError(400, FAKE_MODEL_NAME)]

    response = await send(failing_client, discussion_id, "Hi")

    assert response.status_code == 500
    assert (await db_session.execute(select(AIUsageRecord))).scalars().all() == []
