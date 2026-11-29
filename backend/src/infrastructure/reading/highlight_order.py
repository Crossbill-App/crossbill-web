"""Document order for highlights, shared by the queries that list them."""

from src.domain.common.value_objects.position import Position


def document_order(position: list[int] | None) -> tuple[bool, Position]:
    """Sort key placing highlights in document order, positionless ones last."""
    if position is None:
        return (True, Position(index=0))
    return (False, Position.from_json(position))
