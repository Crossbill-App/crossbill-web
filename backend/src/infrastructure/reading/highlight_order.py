"""The order every listing of a book's highlights shows them in."""

from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM

# An image shares its offset with the text beside it, so ``start_offset`` alone ties.
BOOK_ORDER = (HighlightORM.start_offset, HighlightORM.end_offset, HighlightORM.id)
