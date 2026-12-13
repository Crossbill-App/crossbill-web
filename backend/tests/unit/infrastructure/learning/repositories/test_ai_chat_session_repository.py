"""The kind of a stored AI Chat Session, which no endpoint reads back."""

from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects.ids import AIChatSessionId, ChapterId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSession, AIChatSessionKind
from src.infrastructure.learning.repositories.ai_chat_session_repository import (
    AIChatSessionRepository,
)
from src.models import AIChatSession as AIChatSessionModel
from src.models import Chapter

READER = UserId(1)


@pytest.fixture
def repository(db_session: AsyncSession) -> AIChatSessionRepository:
    return AIChatSessionRepository(db_session)


@pytest.mark.parametrize("kind", list(AIChatSessionKind))
async def test_a_stored_ai_chat_session_keeps_its_kind(
    repository: AIChatSessionRepository, test_chapter: Chapter, kind: AIChatSessionKind
) -> None:
    created = await repository.create(
        AIChatSession.create(
            user_id=READER,
            chapter_id=ChapterId(test_chapter.id),
            kind=kind,
            created_at=datetime.now(UTC),
        )
    )

    found = await repository.find_by_id(created.id, READER)

    assert found is not None
    assert found.kind is kind


async def test_a_stored_kind_that_is_neither_quiz_nor_discussion_does_not_load(
    repository: AIChatSessionRepository, db_session: AsyncSession, test_chapter: Chapter
) -> None:
    row = AIChatSessionModel(
        user_id=READER.value, chapter_id=test_chapter.id, session_type="chat", message_history=[]
    )
    db_session.add(row)
    await db_session.commit()

    with pytest.raises(ValueError, match="chat"):
        await repository.find_by_id(AIChatSessionId(row.id), READER)
