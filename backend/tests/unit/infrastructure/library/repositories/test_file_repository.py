from pathlib import Path

import pytest

from src.application.library.protocols.file_repository import StoredEpubMissingError
from src.infrastructure.library.repositories.file_repository import FileRepository


async def test_get_epub_for_a_name_storage_does_not_hold_raises_stored_epub_missing(
    storage_dir: Path,
) -> None:
    with pytest.raises(StoredEpubMissingError) as raised:
        await FileRepository().get_epub("lost.epub")

    assert raised.value.filename == "lost.epub"
