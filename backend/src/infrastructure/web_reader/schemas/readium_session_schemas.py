"""Our own shape for the Readium session endpoint, as against Readium's shapes."""

from pydantic import BaseModel


class ReadiumSession(BaseModel):
    """What a reader learns when it is handed a publication cookie."""

    expires_in: int
