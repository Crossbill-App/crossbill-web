"""Mapper for ReadingSession ORM ↔ Domain conversion."""

from typing import Any

from src.domain.common.value_objects import (
    BookId,
    CharacterOffset,
    ReadingSessionId,
    UserId,
    XPoint,
)
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.session_offsets import ReadingPlace
from src.infrastructure.common.mappers import orm_id
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM
from src.infrastructure.reading.orm.span_columns import span_values


def _place(xpoint: str | None, offset: CharacterOffset | None) -> ReadingPlace | None:
    if xpoint is None or offset is None:
        return None
    return ReadingPlace(XPoint.parse(xpoint), offset)


def _place_columns(place: ReadingPlace | None) -> tuple[str | None, CharacterOffset | None]:
    if place is None:
        return None, None
    return place.xpoint.to_string(), place.offset


_PLACE_COLUMNS = frozenset({"start_xpoint", "start_offset", "end_xpoint", "end_offset"})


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
            began_at=_place(orm_model.start_xpoint, orm_model.start_offset),
            stopped_at=_place(orm_model.end_xpoint, orm_model.end_offset),
            start_page=orm_model.start_page,
            end_page=orm_model.end_page,
            device_id=orm_model.device_id,
            created_at=orm_model.created_at,
        )

    def row_values(self, domain_entity: ReadingSession) -> dict[str, Any]:
        """The session's columns, keyed by column name, but for its id and user."""
        start_xpoint, start_offset = _place_columns(domain_entity.began_at)
        end_xpoint, end_offset = _place_columns(domain_entity.stopped_at)
        return {
            "book_id": domain_entity.book_id.value,
            "content_hash": domain_entity.content_hash.value,
            "start_time": domain_entity.start_time,
            "end_time": domain_entity.end_time,
            "start_xpoint": start_xpoint,
            "end_xpoint": end_xpoint,
            "start_offset": start_offset,
            "end_offset": end_offset,
            "start_page": domain_entity.start_page,
            "end_page": domain_entity.end_page,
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
            # A missing place can be an xpoint stored without an offset; it stays stored.
            if value is not None or column not in _PLACE_COLUMNS:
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
