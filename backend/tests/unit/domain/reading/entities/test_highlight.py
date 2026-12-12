"""Unit tests for the Highlight aggregate's Withheld and revival state.

Withholding is a second, non-destructive lifecycle alongside soft deletion:
the highlight stays on the web and only disappears from e-readers.
"""

from datetime import datetime

import pytest

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import Placement
from src.domain.common.value_objects.character_offset import CharacterOffset, CharacterRange
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.common.value_objects.xpoint import XPointRange
from src.domain.reading.entities.highlight import Highlight


def _create() -> Highlight:
    return Highlight.create(
        user_id=UserId(1),
        book_id=BookId(2),
        text="A passage worth keeping on the web.",
        device_datetime=datetime(2026, 1, 1, 12, 0),  # noqa: DTZ001 - a device clock
        placement=Placement(
            XPointRange.parse(
                "/body/DocFragment[1]/body/p[1]/text().0",
                "/body/DocFragment[1]/body/p[1]/text().10",
            ),
            CharacterRange(CharacterOffset(0), CharacterOffset(10)),
        ),
    )


def test_new_highlight_is_not_withheld() -> None:
    highlight = _create()

    assert highlight.is_withheld() is False
    assert highlight.withheld_at is None


def test_withholding_stamps_the_time() -> None:
    highlight = _create()

    highlight.withhold()

    assert highlight.is_withheld() is True
    assert highlight.withheld_at is not None


def test_withholding_does_not_soft_delete() -> None:
    highlight = _create()

    highlight.withhold()

    assert highlight.is_deleted() is False
    assert highlight.deleted_at is None


def test_withholding_twice_raises() -> None:
    highlight = _create()
    highlight.withhold()

    with pytest.raises(DomainError):
        highlight.withhold()


def test_soft_delete_does_not_withhold() -> None:
    highlight = _create()

    highlight.soft_delete()

    assert highlight.is_deleted() is True
    assert highlight.is_withheld() is False


@pytest.mark.parametrize(
    ("deleted", "withheld"), [(True, False), (False, True), (True, True)], ids=str
)
def test_revive_brings_a_highlight_back_to_the_web_and_to_e_readers(
    deleted: bool, withheld: bool
) -> None:
    highlight = _create()
    if deleted:
        highlight.soft_delete()
    if withheld:
        highlight.withhold()

    highlight.revive()

    assert highlight.is_deleted() is False
    assert highlight.is_withheld() is False


def test_reviving_a_live_highlight_raises() -> None:
    highlight = _create()

    with pytest.raises(DomainError):
        highlight.revive()
