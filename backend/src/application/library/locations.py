"""The vocabulary the book-locations port speaks besides xpointers and Character
Offsets: the Readium Locator the Web Reader uses, and where one lands in a book.

An anchor is a reference to a place in a book's content. The canonical one is
the KOReader xpointer (``XPointRange``); a Locator is the Readium form of the
same anchor, derived from the xpointer and the EPUB and never authoritative.
See ``docs/adr/0004-web-reader-anchors.md``.

These dataclasses mirror the `Readium Locator
<https://readium.org/architecture/models/locators/>`_ JSON shape, minus the
fields a single EPUB resource cannot supply (``position``, ``totalProgression``,
``title``). They exist so the port speaks in application-layer terms: the
``crossbill-location`` library's own ``Locator`` and ``Confidence`` stop at the
adapter, and swapping the library out would not change this module.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from src.domain.common.value_objects import (
    CharacterOffset,
    CharacterRange,
    XPoint,
    XPointRange,
)


class LocatorNotFoundError(Exception):
    """A readable EPUB does not hold the place a Locator names.

    The quote is not in the resource the ``href`` names, the ``href`` names no
    document of the book, the Locator carries neither text nor a progression, or
    the place holds no text an xpointer can name.
    """


class PlacementConfidence(StrEnum):
    """How surely a Locator was placed.

    Attributes:
        EXACT: The quote occurs once in its resource, or its context settled which
            occurrence it is.
        AMBIGUOUS: The quote occurs several times and its context did not settle
            which; the placement is the first that fits.
        APPROXIMATE: The Locator had no text, so its progression placed it.
    """

    EXACT = "exact"
    AMBIGUOUS = "ambiguous"
    APPROXIMATE = "approximate"


@dataclass(frozen=True)
class LocatorText:
    """A Locator's text quote: the anchored text and what surrounds it.

    Attributes:
        before: Text immediately preceding the quote in the resource.
        highlight: The quoted text; ``""`` for a caret rather than a selection.
        after: Text immediately following the quote.
    """

    before: str | None = None
    highlight: str | None = None
    after: str | None = None

    def to_dict(self) -> dict[str, str]:
        """Serialize to the Readium JSON shape, omitting unset fields."""
        pairs = (("before", self.before), ("highlight", self.highlight), ("after", self.after))
        return {name: value for name, value in pairs if value is not None}


@dataclass(frozen=True)
class LocatorLocations:
    """A Locator's alternative expressions of the same position.

    Attributes:
        progression: Progress through the resource, 0..1. Character-based, so it
            estimates reading progress rather than rendered layout.
        css_selector: A ``querySelector``-resolvable selector for the enclosing
            element. Serialized as ``cssSelector``.
        fragments: Fragment identifiers naming enclosing elements.
    """

    progression: float | None = None
    css_selector: str | None = None
    fragments: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        """Serialize to the Readium JSON shape, omitting unset fields."""
        out: dict[str, object] = {}
        if self.progression is not None:
            out["progression"] = self.progression
        if self.css_selector is not None:
            out["cssSelector"] = self.css_selector
        if self.fragments:
            out["fragments"] = list(self.fragments)
        return out


@dataclass(frozen=True)
class Locator:
    """The Readium form of an anchor, pointing into one resource of a book.

    Attributes:
        href: The resource's path inside the EPUB container, percent-encoded as
            a URI reference -- what a navigator resolves against the publication
            base.
        type: The resource's media type.
        locations: Alternative expressions of the position.
        text: The textual anchor.
    """

    href: str
    type: str
    locations: LocatorLocations = field(default_factory=LocatorLocations)
    text: LocatorText = field(default_factory=LocatorText)

    def to_dict(self) -> dict[str, object]:
        """Serialize to the Readium Locator JSON shape, omitting unset fields."""
        out: dict[str, object] = {"href": self.href, "type": self.type}
        if locations := self.locations.to_dict():
            out["locations"] = locations
        if text := self.text.to_dict():
            out["text"] = text
        return out

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Locator":
        """Read a Locator back from what :meth:`to_dict` wrote.

        Everything but ``href`` and ``type`` is read with ``get``, because
        ``to_dict`` leaves out whatever was unset.
        """
        locations: dict[str, Any] = payload.get("locations", {})
        text: dict[str, Any] = payload.get("text", {})
        return cls(
            href=payload["href"],
            type=payload["type"],
            locations=LocatorLocations(
                progression=locations.get("progression"),
                css_selector=locations.get("cssSelector"),
                fragments=tuple(locations.get("fragments", ())),
            ),
            text=LocatorText(
                before=text.get("before"),
                highlight=text.get("highlight"),
                after=text.get("after"),
            ),
        )


@dataclass(frozen=True)
class Placement:
    """Where a Locator landed: one resolved span, in both of the book's coordinates.

    Attributes:
        xpoints: The span as KOReader writes it -- what would be stored, if the
            caller trusts the confidence.
        offsets: The span's Character Offsets.
        confidence: How surely the Locator was placed. Nothing is filtered on it
            here; a caller that stores the placement sets its own floor.
    """

    xpoints: XPointRange
    offsets: CharacterRange
    confidence: PlacementConfidence


@dataclass(frozen=True)
class LinkTarget:
    """Where a link into the book leads, such as a table-of-contents entry: the start
    of an element, in both of the book's coordinates."""

    xpoint: XPoint
    offset: CharacterOffset


@dataclass(frozen=True)
class Caret:
    """A place in the book with no extent, as a Character Offset and as a Locator with an
    empty quote. ``locator`` is ``None`` when no Locator can be written for the place."""

    offset: CharacterOffset
    locator: Locator | None
