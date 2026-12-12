"""The file names a book file repository accepts."""


def validate_filename(filename: str) -> None:
    """Refuse a filename carrying a path traversal sequence."""
    if "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError(f"Invalid filename: {filename}")
