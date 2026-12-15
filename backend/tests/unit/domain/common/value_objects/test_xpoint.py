"""Tests for XPoint value objects."""

import pytest

from src.domain.common.value_objects.xpoint import XPoint


@pytest.mark.parametrize(
    "spelling",
    [
        "/body/DocFragment[12]/body/div/p[88]/text()[1].223",
        "/body/DocFragment[20]/body/div/p[1]/img.0",
        # A single-spine EPUB's xpoint, with no DocFragment at all.
        "/body/div[1]/p[5]/text().42",
        # crossbill-location writes a bare ``DocFragment`` for a book with one spine document.
        "/body/DocFragment/body/div/p/text().3",
    ],
)
def test_an_xpoint_is_the_string_it_was_parsed_from(spelling: str) -> None:
    """KOReader recognises its own highlights by the string, so no spelling is rewritten."""
    assert XPoint.parse(spelling).to_string() == spelling
