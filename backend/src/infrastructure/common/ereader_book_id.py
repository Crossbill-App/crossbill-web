"""The E-reader Book ID as the KOReader plugin sends it: in a path, a form or a body."""

from typing import Annotated

from fastapi import Form, Path
from pydantic import Field

_MAX_LENGTH = 255

EreaderBookIdPath = Annotated[str, Path()]

EreaderBookIdForm = Annotated[str, Form(min_length=1, max_length=_MAX_LENGTH)]

EreaderBookIdField = Annotated[
    str,
    Field(
        min_length=1,
        max_length=_MAX_LENGTH,
        description="The E-reader Book ID: the id the e-reader names the book by",
    ),
]
