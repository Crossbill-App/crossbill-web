"""Gives Sources their ids and reads the markers, such as ``[s3]``, that cite them."""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Discriminator, TypeAdapter
from pydantic_ai import ModelMessage
from pydantic_ai.messages import ModelRequest, TextPart, ToolReturnPart

from src.application.learning.protocols.ai_chat_session_sources import (
    BookTextSource,
    CitedSource,
    DigestSource,
    HighlightSource,
    NoteSource,
    Source,
    SourceId,
)

_IDS = r"\s*s\d{1,9}(?:[,;\s]+s\d{1,9})*\s*"
_MARKER = re.compile(rf"(?P<space>[ \t]*)\[(?P<ids>{_IDS})\]")
_ID = re.compile(r"s\d+")
#: One result: the line that starts with its id, and the indented or blank lines under it.
_RESULT = re.compile(r"^- \[(?P<id>s\d+)\].*(?:\n+[^\S\n].*)*\n?", re.MULTILINE)
#: The heading of a group whose results were all removed.
_EMPTY_GROUP = re.compile(r"^--- .* ---\n(?:\n+|\Z)", re.MULTILINE)

#: A search result removed from the history leaves its id without a source, so that no other gets it.
_STORED_SOURCES: TypeAdapter[dict[SourceId, Source | None]] = TypeAdapter(
    dict[SourceId, Annotated[Source, Discriminator("kind")] | None]
)

SourceKey = (
    tuple[Literal["highlight", "note", "digest"], int] | tuple[Literal["book_text"], int, str, str]
)


def source_key(source: Source) -> SourceKey:
    """What makes a Source found twice the same one."""
    match source:
        case HighlightSource():
            return source.kind, source.highlight_id
        case NoteSource():
            return source.kind, source.note_id
        case DigestSource():
            return source.kind, source.chapter_id
        case BookTextSource():
            return source.kind, source.book.id, source.start_xpoint, source.end_xpoint


class AIChatSessionSources:
    """Every Source found in one AI Chat Session, by its id."""

    def __init__(self, found: Mapping[SourceId, Source], *, highest_used: int) -> None:
        self._by_id = dict(found)
        self._ids = {source_key(source): id_ for id_, source in self._by_id.items()}
        self._highest_used = highest_used

    @classmethod
    def from_history(cls, messages: Sequence[ModelMessage]) -> "AIChatSessionSources":
        found: dict[SourceId, Source] = {}
        # An id the model made up stays in its old replies, where a new Source must not match it.
        used = _cited_ids(messages)
        for message in messages:
            for part in message.parts:
                if isinstance(part, ToolReturnPart) and part.metadata is not None:
                    stored = _STORED_SOURCES.validate_python(part.metadata)
                    used |= stored.keys()
                    found |= {id_: source for id_, source in stored.items() if source is not None}
        return cls(found, highest_used=max((int(id_[1:]) for id_ in used), default=0))

    def add(self, sources: Iterable[Source]) -> dict[SourceKey, SourceId]:
        """The id of each source: the one it already has, or the next that was never used."""
        ids: dict[SourceKey, SourceId] = {}
        for source in sources:
            key = source_key(source)
            id_ = self._ids.get(key) or self._next_id()
            self._ids[key] = ids[key] = id_
            self._by_id[id_] = source
        return ids

    def stored(self, ids: Collection[SourceId]) -> dict[str, Any]:
        """These sources as the metadata that ``from_history`` reads back."""
        return _STORED_SOURCES.dump_python({id_: self._by_id[id_] for id_ in ids}, mode="json")

    def cited_in(self, text: str) -> list[CitedSource]:
        """The sources the text cites, in the order of their first marker."""
        return [CitedSource(id_, self._by_id[id_]) for id_ in _ids_in(text) if id_ in self._by_id]

    def check(self, text: str) -> "CheckedText":
        def known_markers(marker: re.Match[str]) -> str:
            known = [id_ for id_ in _ids_in(marker.group()) if id_ in self._by_id]
            return marker["space"] + "".join(f"[{id_}]" for id_ in known) if known else ""

        return CheckedText(
            text=_MARKER.sub(known_markers, text).strip(),
            unknown_ids=[id_ for id_ in _ids_in(text) if id_ not in self._by_id],
        )

    def _next_id(self) -> SourceId:
        self._highest_used += 1
        return SourceId(f"s{self._highest_used}")


@dataclass(frozen=True)
class CheckedText:
    """A text with one id in each marker, without the ids that name no source."""

    text: str
    unknown_ids: Sequence[SourceId]


def without_uncited_results(messages: Sequence[ModelMessage]) -> list[ModelMessage]:
    """The history with only the Sources that the model's own text cites."""
    cited = _cited_ids(messages)
    return [
        replace(message, parts=[_with_only_cited(part, cited) for part in message.parts])
        if isinstance(message, ModelRequest)
        else message
        for message in messages
    ]


def _with_only_cited[Part](part: Part, cited: set[SourceId]) -> Part | ToolReturnPart:
    if not isinstance(part, ToolReturnPart) or part.metadata is None:
        return part
    stored = {id_: source if id_ in cited else None for id_, source in part.metadata.items()}
    if stored == part.metadata:
        return part
    line = f"(Results removed because no reply cited them: {len(stored.keys() - cited)})"
    if stored.keys().isdisjoint(cited):
        return replace(part, content=line, metadata=stored)
    kept = _RESULT.sub(
        lambda result: result.group() if result["id"] in cited else "", str(part.content)
    )
    kept = _EMPTY_GROUP.sub("", kept)
    return replace(part, content=f"{kept.rstrip()}\n\n{line}", metadata=stored)


def _cited_ids(messages: Iterable[ModelMessage]) -> set[SourceId]:
    return {
        id_
        for message in messages
        for part in message.parts
        if isinstance(part, TextPart)
        for id_ in _ids_in(part.content)
    }


def without_markers(text: str) -> str:
    return _MARKER.sub("", text)


def with_markers_defused(text: str) -> str:
    """The text with round brackets where it looks like a marker, so that a quote of it cites nothing."""
    return _MARKER.sub(r"\g<space>(\g<ids>)", text)


#: Takes the markers out of a tool argument before it is validated, so that one of only markers is blank.
WithoutMarkers = BeforeValidator(
    lambda value: without_markers(value) if isinstance(value, str) else value
)


def _ids_in(text: str) -> list[SourceId]:
    """The ids in the text's markers, each once, in the order of first use."""
    ids = (id_ for marker in _MARKER.finditer(text) for id_ in _ID.findall(marker["ids"]))
    return [SourceId(id_) for id_ in dict.fromkeys(ids)]
