"""Writes out single pieces of the user's content for the model, each cut to size."""

from textwrap import indent

from src.domain.notes.entities.note import NoteKind

#: Of one passage, Highlight Note, note body, digest or question, so that none can fill a tool's answer.
MAX_ENTRY_TEXT_CHARS = 1_000


def highlight_entry(heading: str, passage: str, highlight_note: str | None) -> str:
    entry = f"- {heading}:\n{nested(passage)}"
    if highlight_note:
        entry += f"\n  Highlight Note:\n{nested(highlight_note, depth=2)}"
    return entry


def note_entry(title: str, kind: str | None, body: str, *, place: str = "") -> str:
    heading = f"- {title} ({kind or NoteKind.OTHER}){place}"
    return f"{heading}:\n{nested(body)}" if body.strip() else heading


def nested(text: str, *, depth: int = 1) -> str:
    """The text cut to size and indented, so that no line of it reads as a heading."""
    text = text.strip()
    if len(text) > MAX_ENTRY_TEXT_CHARS:
        text = f"{text[:MAX_ENTRY_TEXT_CHARS]} [cut]"
    return indent(text, "  " * depth)


def inline(text: str) -> str:
    return " ".join(text.split())
