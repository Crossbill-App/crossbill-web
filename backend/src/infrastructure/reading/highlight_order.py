"""The order every listing of a book's highlights shows them in."""

from sqlalchemy import nulls_last

from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM

# An image shares its offset with the text beside it, so ``start_offset`` alone ties.
# A row the offsets job has not counted yet has none, and sorts last on every dialect.
BOOK_ORDER = (
    nulls_last(HighlightORM.start_offset),
    nulls_last(HighlightORM.end_offset),
    HighlightORM.id,
)
