"""Mapper for ReadingSession ORM ↔ Domain conversion."""

from typing import Any

from src.domain.common.value_objects import (
    BookId,
    ContentHash,
    ReadingSessionId,
    UserId,
    XPoint,
)
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.reading_place import ReadingPlace
from src.infrastructure.common.mappers import orm_id
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM
from src.infrastructure.reading.orm.span_columns import span_values


class ReadingSessionMapper:
    """Mapper for ReadingSession ORM ↔ Domain conversion."""

    def to_domain(self, orm_model: ReadingSessionORM) -> ReadingSession:
        """
        Convert ORM model to domain entity.

        Uses constructor directly (NOT factory method) for reconstitution from database.
        """
        return ReadingSession(
            id=ReadingSessionId(orm_model.id),
            user_id=UserId(orm_model.user_id),
            book_id=BookId(orm_model.book_id),
            start_time=orm_model.start_time,
            end_time=orm_model.end_time,
            stopped_at=ReadingPlace(XPoint.parse(orm_model.end_xpoint), orm_model.end_offset),
            device_id=orm_model.device_id,
            content_hash=ContentHash(orm_model.content_hash),
            created_at=orm_model.created_at,
        )

    def row_values(self, domain_entity: ReadingSession) -> dict[str, Any]:
        """The session's columns, keyed by column name, but for its id, user and Locator."""
        return {
            "book_id": domain_entity.book_id.value,
            "content_hash": domain_entity.content_hash.value,
            "start_time": domain_entity.start_time,
            "end_time": domain_entity.end_time,
            "end_xpoint": domain_entity.stopped_at.xpoint.to_string(),
            "end_offset": domain_entity.stopped_at.offset,
            "device_id": domain_entity.device_id,
        }

    def to_orm(
        self, domain_entity: ReadingSession, orm_model: ReadingSessionORM | None = None
    ) -> ReadingSessionORM:
        """
        Convert domain entity to ORM model.

        Handles both create (orm_model=None) and update (orm_model provided).
        """
        if orm_model is None:
            orm_model = ReadingSessionORM(id=orm_id(domain_entity.id))
        orm_model.user_id = domain_entity.user_id.value
        for column, value in self.row_values(domain_entity).items():
            setattr(orm_model, column, value)
        return orm_model

    def page_view_values(self, reading_session_id: int, page_view: PageView) -> dict[str, Any]:
        """Convert a Page View to the row it is inserted as."""
        return {
            "reading_session_id": reading_session_id,
            **span_values(page_view.xpoints, page_view.offsets),
            "shown_at": page_view.shown_at,
            "duration_ms": page_view.duration_ms,
        }
