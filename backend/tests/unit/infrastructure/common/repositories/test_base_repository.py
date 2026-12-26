"""What a delete through ``BaseRepository`` costs and whom it spares.

That the row and its links are gone is covered through the endpoints; these pin
the statement count, which no endpoint can observe, and the ownership scope.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects.ids import FlashcardId, UserId
from src.infrastructure.learning.repositories.flashcard_repository import FlashcardRepository
from tests.conftest import OTHER_USER_ID, recorded_statements


async def test_deleting_a_loaded_row_takes_one_statement(
    db_session: AsyncSession, test_flashcard: models.Flashcard, test_user: models.User
) -> None:
    flashcards = FlashcardRepository(db_session)
    flashcard_id, owner = FlashcardId(test_flashcard.id), UserId(test_user.id)
    assert await flashcards.find_by_id(flashcard_id, owner) is not None

    with recorded_statements(db_session) as statements:
        deleted = await flashcards.delete(flashcard_id, owner)

    assert deleted is True
    assert [statement.split()[0] for statement in statements] == ["DELETE"]
    assert test_flashcard not in db_session
    assert await flashcards.find_by_id(flashcard_id, owner) is None


async def test_a_row_is_deleted_only_by_its_owner(
    db_session: AsyncSession, test_flashcard: models.Flashcard, test_user: models.User
) -> None:
    flashcards = FlashcardRepository(db_session)
    flashcard_id = FlashcardId(test_flashcard.id)

    by_stranger = await flashcards.delete(flashcard_id, UserId(OTHER_USER_ID))
    by_owner = await flashcards.delete(flashcard_id, UserId(test_user.id))

    assert (by_stranger, by_owner) == (False, True)
