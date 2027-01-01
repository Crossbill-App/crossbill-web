"""Tests for the sources that the assistant's replies cite in an AI Chat Session."""

from collections.abc import Iterator

import pytest
from httpx import AsyncClient
from pydantic_ai.messages import ModelResponse
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from src.domain.learning.entities.ai_chat_session import AIChatSessionKind
from src.models import Book, Chapter, Highlight, User
from tests.ai_helpers import (
    ScriptedModel,
    reply_to,
    search,
    stored_ai_chat_session,
    text_response,
    tool_call_response,
    tool_returns,
)
from tests.conftest import create_test_book, create_test_chapter
from tests.fakes import FakeEmbeddingClient
from tests.semantic_helpers import (
    CLOSE,
    LESS_CLOSE,
    embeddings_enabled,
    plant_embedded_digest,
    plant_embedded_highlight,
    plant_embedded_note,
)


@pytest.fixture(autouse=True)
def every_query_is_close(override_embedding_client: FakeEmbeddingClient) -> Iterator[None]:
    with embeddings_enabled():
        yield


@pytest.fixture
async def highlight(db_session: AsyncSession, test_book: Book, test_chapter: Chapter) -> Highlight:
    """The first thing a search finds, and so ``s1``."""
    return await plant_embedded_highlight(
        db_session, test_book, "Gates keep sheep.", vector=CLOSE, chapter=test_chapter
    )


def search_answer(scripted_model: ScriptedModel) -> str:
    """What the last search of the last message told the model."""
    return str(tool_returns(scripted_model.received_conversations[-1][-1])[-1].content)


def tool_answers_in_the_history(scripted_model: ScriptedModel) -> list[str]:
    """What the tools answered, in the last conversation the model received."""
    return [
        str(part.content)
        for message in scripted_model.received_conversations[-1]
        for part in tool_returns(message)
    ]


@pytest.mark.parametrize(
    "kind", [AIChatSessionKind.DISCUSSION, AIChatSessionKind.QUESTION_DISCUSSION]
)
async def test_a_reply_lists_the_sources_it_cites_in_the_order_of_first_use(
    kind: AIChatSessionKind,
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    test_book: Book,
    test_chapter: Chapter,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    await plant_embedded_highlight(db_session, test_book, "Uncited.", vector=LESS_CLOSE)
    note = await plant_embedded_note(
        db_session,
        test_book.user_id,
        "Gate",
        body="A way in.",
        books=(test_book,),
        vector=CLOSE,
    )
    await plant_embedded_digest(
        db_session,
        test_book,
        "Openings",
        summary="On gates.",
        keypoints=["They open.", "They shut."],
        vector=CLOSE,
    )
    book = {"id": test_book.id, "title": test_book.title}
    ai_chat_session = await stored_ai_chat_session(
        db_session, test_chapter, kind, test_book.user_id
    )

    reply = await reply_to(
        client,
        ai_chat_session.id,
        scripted_model,
        search(),
        text_response("They open [s9]."),
        text_response("They open [s4]. They keep sheep [s1, s3], as you wrote [s3]."),
    )

    assert reply["message"] == "They open [s4]. They keep sheep [s1][s3], as you wrote [s3]."
    digest_source, *others = reply["sources"]
    assert digest_source.pop("chapter_id") != test_chapter.id
    assert digest_source == {
        "id": "s4",
        "kind": "digest",
        "book": book,
        "chapter_name": "Openings",
        "text": "On gates.\n- They open.\n- They shut.",
    }
    assert others == [
        {
            "id": "s1",
            "kind": "highlight",
            "highlight_id": highlight.id,
            "book": book,
            "chapter_name": test_chapter.name,
            "text": "Gates keep sheep.",
        },
        {
            "id": "s3",
            "kind": "note",
            "note_id": note.id,
            "book": book,
            "title": "Gate",
            "text": "A way in.",
        },
    ]


async def test_a_cited_note_opens_in_the_book_of_the_ai_chat_session_when_it_is_linked_to_it(
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    test_user: User,
    test_book: Book,
    scripted_model: ScriptedModel,
) -> None:
    later = await create_test_book(db_session, test_user.id, title="Later")
    chapter = await create_test_chapter(db_session, later, "Walls")
    discussion = await stored_ai_chat_session(
        db_session, chapter, AIChatSessionKind.DISCUSSION, test_user.id
    )
    for title, books, vector in (
        ("Both", (test_book, later), CLOSE),
        ("Elsewhere", (test_book,), [0.9, 0.1]),
        ("No book", (), LESS_CLOSE),
    ):
        await plant_embedded_note(db_session, test_user.id, title, books=books, vector=vector)

    reply = await reply_to(
        client,
        discussion.id,
        scripted_model,
        search(scope="library"),
        text_response("See [s1][s2][s3]."),
    )

    assert [source["book"] and source["book"]["title"] for source in reply["sources"]] == [
        "Later",
        test_book.title,
        None,
    ]


async def test_a_long_source_is_cut(
    client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    test_book: Book,
    scripted_model: ScriptedModel,
) -> None:
    await plant_embedded_highlight(db_session, test_book, "h" * 1_500, vector=CLOSE)

    reply = await reply_to(
        client, discussion_id, scripted_model, search(), text_response("Yes [s1].")
    )

    assert reply["sources"][0]["text"] == "h" * 1_000 + "..."


async def test_a_source_keeps_its_id_while_it_is_in_the_history(
    client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    test_book: Book,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    await reply_to(client, discussion_id, scripted_model, search(), text_response("Yes [s1]."))
    db_session.expire_all()
    await db_session.refresh(test_book)
    await plant_embedded_highlight(db_session, test_book, "Gates creak.", vector=[0.9, 0.1])

    await reply_to(
        client, discussion_id, scripted_model, search(), search(), text_response("Yes [s2].")
    )

    found = search_answer(scripted_model)
    assert found.index("[s1] Highlight") < found.index("Gates keep sheep.")
    assert found.index("[s2] Highlight") < found.index("Gates creak.")
    assert "s3" not in found


async def test_only_the_cited_sources_stay_in_the_history(
    client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    test_book: Book,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    await plant_embedded_note(
        db_session,
        test_book.user_id,
        "Gate",
        body="A way in.\n\n- [s1] Or out.",
        books=(test_book,),
        vector=CLOSE,
    )
    await plant_embedded_note(
        db_session,
        test_book.user_id,
        "Hinge",
        body="Uncited.\r\n\r\nStray.\n\u00a0\nScrap.",
        books=(test_book,),
        vector=CLOSE,
    )
    await plant_embedded_digest(
        db_session, test_book, "Openings", summary="Unused.", keypoints=[], vector=CLOSE
    )
    await reply_to(client, discussion_id, scripted_model, search(), text_response("In [s2]."))
    whole = search_answer(scripted_model)
    db_session.expire_all()

    reply = await reply_to(client, discussion_id, scripted_model, text_response("Out [s2]."))

    [kept] = tool_answers_in_the_history(scripted_model)
    note = whole[whole.index("- [s2]") : whole.index("- [s3]")].strip()
    assert "Or out." in note
    assert note in kept
    assert kept.endswith("(Results removed because no reply cited them: 3)")
    for removed in (
        "Gates keep sheep.",
        "Hinge",
        "Uncited.",
        "Stray.",
        "Scrap.",
        "Unused.",
        "[s1]",
        "[s3]",
        "[s4]",
    ):
        assert removed not in kept
    assert [source["title"] for source in reply["sources"]] == ["Gate"]


async def test_sources_cited_by_an_earlier_reply_stay(
    client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    await reply_to(client, discussion_id, scripted_model, search(), text_response("Sheep [s1]."))
    whole = search_answer(scripted_model)
    db_session.expire_all()
    await reply_to(client, discussion_id, scripted_model, search(), text_response("Uncited."))
    db_session.expire_all()

    reply = await reply_to(client, discussion_id, scripted_model, text_response("Yes [s1]."))

    assert tool_answers_in_the_history(scripted_model)[0] == whole
    assert [source["text"] for source in reply["sources"]] == ["Gates keep sheep."]


async def test_the_id_of_a_removed_result_is_never_given_out_again(
    client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    for id_ in ("s1", "s2", "s3"):
        await reply_to(client, discussion_id, scripted_model, search(), text_response("Uncited."))
        assert f"[{id_}] Highlight" in search_answer(scripted_model)
        db_session.expire_all()

    reply = await reply_to(
        client, discussion_id, scripted_model, text_response("Yes [s3]."), text_response("Yes.")
    )

    assert (
        tool_answers_in_the_history(scripted_model)
        == ["(Results removed because no reply cited them: 1)"] * 3
    )
    assert (reply["message"], reply["sources"]) == ("Yes.", [])


async def test_the_results_of_other_tools_stay(
    client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    await reply_to(
        client,
        discussion_id,
        scripted_model,
        tool_call_response("read_chapter_material"),
        tool_call_response("list_books"),
        search(),
        text_response("Uncited."),
    )
    before = tool_answers_in_the_history(scripted_model)
    db_session.expire_all()

    await reply_to(client, discussion_id, scripted_model, text_response("Yes."))

    after = tool_answers_in_the_history(scripted_model)
    assert (len(before), after[:2]) == (3, before[:2])
    assert after[2] != before[2]


async def test_a_reply_with_an_unknown_marker_goes_back_to_the_model_once(
    client: AsyncClient,
    discussion_id: int,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    reply = await reply_to(
        client,
        discussion_id,
        scripted_model,
        search(),
        text_response("They keep sheep [s1, s8] and creak [s9]."),
        text_response("They keep sheep [s1]."),
    )

    assert reply["message"] == "They keep sheep [s1]."
    assert [source["id"] for source in reply["sources"]] == ["s1"]
    assert "the id s8, s9." in str(scripted_model.received_conversations[-1][-1])
    tool_choices = [
        (info.model_settings or {}).get("tool_choice")
        for info in scripted_model.received_agent_infos
    ]
    assert tool_choices == [None, None, "none"]


@pytest.mark.parametrize(
    ("corrected", "expected"),
    [
        ("Gates [s9] creak [s8, s1]\n[s7]- loudly.", "Gates creak [s1]\n- loudly."),
        ("", "They keep sheep."),
        ("[s9]", "They keep sheep."),
    ],
    ids=["unknown again", "empty", "only a marker"],
)
async def test_an_unknown_marker_that_is_not_corrected_is_removed_and_logged(
    corrected: str,
    expected: str,
    client: AsyncClient,
    discussion_id: int,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    with capture_logs() as logs:
        reply = await reply_to(
            client,
            discussion_id,
            scripted_model,
            search(),
            text_response("They keep sheep [s9]."),
            text_response(corrected),
        )

    assert reply["message"] == expected
    first, *_ = [log for log in logs if log["event"] == "unknown_source_ids_cited"]
    assert (first["source_ids"], first["log_level"]) == (["s9"], "warning")


async def test_an_unknown_marker_in_the_last_reply_the_model_may_give_is_removed(
    client: AsyncClient,
    discussion_id: int,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    reply = await reply_to(
        client, discussion_id, scripted_model, *[search()] * 7, text_response("Gates [s9].")
    )

    assert reply["message"] == "Gates."
    assert len(scripted_model.received_conversations) == 8


async def test_an_unknown_marker_after_an_empty_reply_is_removed(
    client: AsyncClient, discussion_id: int, scripted_model: ScriptedModel
) -> None:
    reply = await reply_to(
        client, discussion_id, scripted_model, text_response(""), text_response("Gates [s1].")
    )

    assert reply["message"] == "Gates."


@pytest.mark.parametrize(
    "responses",
    [("[s9]", "[s9]"), ("[s9]", ""), ("", "[s9]")],
    ids=["twice", "then empty", "after empty"],
)
async def test_a_reply_of_only_unknown_markers_does_not_fail_the_message(
    responses: tuple[str, ...],
    client: AsyncClient,
    discussion_id: int,
    scripted_model: ScriptedModel,
) -> None:
    reply = await reply_to(
        client, discussion_id, scripted_model, *(text_response(text) for text in responses)
    )

    assert reply["message"]
    assert "[" not in reply["message"]


async def test_an_id_the_model_made_up_is_never_given_to_a_source(
    client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    await reply_to(client, discussion_id, scripted_model, text_response("Gates creak [s2]."))
    db_session.expire_all()

    await reply_to(client, discussion_id, scripted_model, search(), text_response("Yes."))

    assert "[s3] Highlight" in search_answer(scripted_model)


async def test_text_that_looks_like_a_marker_reaches_the_model_in_round_brackets(
    client: AsyncClient,
    discussion_id: int,
    db_session: AsyncSession,
    test_user: User,
    scripted_model: ScriptedModel,
) -> None:
    book = await create_test_book(db_session, test_user.id, title="On [s1]")
    chapter = await create_test_chapter(db_session, book, "Of [s1, s2]")
    await plant_embedded_highlight(
        db_session, book, "As shown [s1].", vector=CLOSE, chapter=chapter, highlight_note="Hm [s2]"
    )
    await plant_embedded_note(
        db_session, test_user.id, "Gate [s1]", body="In [ s3 ].", books=(book,), vector=CLOSE
    )

    reply = await reply_to(
        client, discussion_id, scripted_model, search(scope="library"), text_response("Yes [s1].")
    )

    found = search_answer(scripted_model)
    assert 'Highlight in "On (s1)"' in found
    assert 'chapter "Of (s1, s2)"' in found
    for text in ("As shown (s1).", "Hm (s2)", "Gate (s1)", "In ( s3 )."):
        assert text in found
    assert (found.count("[s1]"), found.count("[s2]")) == (1, 1)
    assert reply["sources"][0]["text"] == "As shown [s1]."


async def test_suggestions_contain_no_markers(
    client: AsyncClient,
    discussion_id: int,
    highlight: Highlight,
    scripted_model: ScriptedModel,
) -> None:
    def draft_note(**note: str) -> ModelResponse:
        return tool_call_response("draft_note", kind="term", **note)

    reply = await reply_to(
        client,
        discussion_id,
        scripted_model,
        search(),
        tool_call_response(
            "draft_flashcards",
            flashcards=[{"question": "What keeps sheep [s1]?", "answer": "Gates [s1, s9]."}],
        ),
        draft_note(title="Gate [s1]", body="[s1]"),
        draft_note(title="Gate [s1]", body="It keeps sheep [s1][s9]."),
        text_response("Here they are."),
    )

    assert [(f["question"], f["answer"]) for f in reply["flashcard_suggestions"]] == [
        ("What keeps sheep?", "Gates.")
    ]
    assert [(n["title"], n["body"]) for n in reply["note_suggestions"]] == [
        ("Gate", "It keeps sheep.")
    ]


async def test_a_quiz_keeps_what_only_looks_like_a_marker(
    client: AsyncClient,
    ai_enabled: None,
    db_session: AsyncSession,
    test_user: User,
    test_chapter: Chapter,
    scripted_model: ScriptedModel,
) -> None:
    quiz = await stored_ai_chat_session(
        db_session, test_chapter, AIChatSessionKind.QUIZ, test_user.id
    )

    reply = await reply_to(client, quiz.id, scripted_model, text_response("What is rows[s1]?"))

    assert (reply["message"], reply["sources"]) == ("What is rows[s1]?", [])
