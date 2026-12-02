"""How far into a book its reader has got: the end offset of their latest Reading Session."""

from sqlalchemy import ScalarSelect, select

from src.domain.common.value_objects import CharacterOffset
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM


def latest_reading_offset(book_id: int, user_id: int) -> ScalarSelect[CharacterOffset | None]:
    return (
        select(ReadingSessionORM.end_offset)
        .where(
            ReadingSessionORM.book_id == book_id,
            ReadingSessionORM.user_id == user_id,
        )
        .order_by(ReadingSessionORM.start_time.desc(), ReadingSessionORM.id.desc())
        .limit(1)
        .scalar_subquery()
    )
