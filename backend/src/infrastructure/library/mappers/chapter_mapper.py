from src.domain.common.value_objects.character_offset import CharacterRange
from src.domain.common.value_objects.ids import BookId, ChapterId
from src.domain.library.entities.chapter import Chapter
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM


class ChapterMapper:
    """Mapper for Chapter ORM ↔ Domain conversion."""

    def to_domain(self, orm_model: ChapterORM) -> Chapter:
        """Convert ORM model to domain entity."""
        return Chapter.create_with_id(
            id=ChapterId(orm_model.id),
            book_id=BookId(orm_model.book_id),
            name=orm_model.name,
            created_at=orm_model.created_at,
            chapter_number=orm_model.chapter_number,
            parent_id=ChapterId(orm_model.parent_id) if orm_model.parent_id else None,
            start_xpoint=orm_model.start_xpoint,
            end_xpoint=orm_model.end_xpoint,
            starred_at=orm_model.starred_at,
            offsets=CharacterRange(orm_model.start_offset, orm_model.end_offset),
        )
