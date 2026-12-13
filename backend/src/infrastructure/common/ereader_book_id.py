"""The E-reader Book ID under the name the KOReader plugin sends it by."""

from typing import Annotated

from fastapi import Form, Path
from pydantic import Field

_WIRE_NAME = "client_book_id"
_MAX_LENGTH = 255

EreaderBookIdPath = Annotated[str, Path(alias=_WIRE_NAME)]

EreaderBookIdForm = Annotated[str, Form(alias=_WIRE_NAME, min_length=1, max_length=_MAX_LENGTH)]

EreaderBookIdField = Annotated[
    str,
    Field(
        min_length=1,
        max_length=_MAX_LENGTH,
        validation_alias=_WIRE_NAME,
        description="The E-reader Book ID: the id the e-reader names the book by",
    ),
]
