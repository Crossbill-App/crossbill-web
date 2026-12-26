"""Response-schema builders for the shared highlight row.

Lives beside the schema it produces so that every router rendering a highlight
-- book details, in-book search -- gets the same field mapping.
"""

from src.application.common.queries.highlight_row import HighlightRow
from src.infrastructure.learning.schemas.flashcard_schemas import Flashcard
from src.infrastructure.reading.schemas.highlight_schemas import Highlight, HighlightLabel
from src.infrastructure.tagging.schemas.tag_schemas import TagInBook


def build_highlight_schema(highlight: HighlightRow) -> Highlight:
    """Build the Highlight schema from a highlight in a read model."""
    return Highlight(
        id=highlight.id,
        book_id=highlight.book_id,
        chapter_id=highlight.chapter_id,
        text=highlight.text,
        chapter=highlight.chapter_name,
        chapter_number=highlight.chapter_number,
        datetime=highlight.datetime,
        label=HighlightLabel(
            color=highlight.label.color,
            text=highlight.label.text,
            color_code=highlight.label.color_code,
        )
        if highlight.label
        else None,
        withheld=highlight.withheld,
        starred=highlight.starred,
        flashcards=[Flashcard.model_validate(flashcard) for flashcard in highlight.flashcards],
        tags=[
            TagInBook(id=tag.id, name=tag.name, tag_group_id=tag.tag_group_id)
            for tag in highlight.tags
        ],
        created_at=highlight.created_at,
        updated_at=highlight.updated_at,
    )
