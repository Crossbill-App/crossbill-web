"""Reading session and chapter content MCP tools."""

import json

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from crossbill_mcp.client import CrossbillClient


def register_reading_tools(server: FastMCP, client: CrossbillClient) -> None:
    """Register Reading Session and chapter content tools."""

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    async def get_reading_sessions(
        book_id: int, limit: int = 30, offset: int = 0
    ) -> str:
        """Get Reading Sessions for a book.

        Each Reading Session carries `pages_read` and `standard_page_ranges`: the standard pages
        of 1,500 characters it had on screen long enough to read. `reading_seconds`
        is its reading time: the durations of its Page Views summed, which can be
        less than the span from `start_time` to `end_time`.

        Args:
            book_id: The ID of the book
            limit: Maximum number of Reading Sessions to return (default 30)
            offset: Pagination offset (default 0)
        """
        result = await client.get_reading_sessions(book_id, limit=limit, offset=offset)
        return json.dumps(result, indent=2, default=str)

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    async def get_chapter_content(chapter_id: int) -> str:
        """Get the full text content of a chapter from the EPUB file.

        Use this to read and analyze the actual book content.

        Args:
            chapter_id: The ID of the chapter
        """
        result = await client.get_chapter_content(chapter_id)
        return json.dumps(result, indent=2, default=str)
