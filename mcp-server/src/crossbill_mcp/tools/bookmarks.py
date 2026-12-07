"""Bookmark-related MCP tools."""

import json

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from crossbill_mcp.client import CrossbillClient


def register_bookmark_tools(server: FastMCP, client: CrossbillClient) -> None:
    """Register bookmark-related tools with the MCP server."""

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    async def list_bookmarks(book_id: int) -> str:
        """Get every bookmark in a book, with the highlight each one marks.

        Args:
            book_id: The ID of the book
        """
        result = await client.get_bookmarks(book_id)
        return json.dumps(result, indent=2, default=str)

    @server.tool()
    async def create_bookmark(book_id: int, highlight_id: int) -> str:
        """Create a bookmark for a highlight.

        Args:
            book_id: The ID of the book
            highlight_id: The ID of the highlight to bookmark
        """
        result = await client.create_bookmark(book_id, highlight_id)
        return json.dumps(result, indent=2, default=str)

    @server.tool(annotations=ToolAnnotations(destructiveHint=True, readOnlyHint=False))
    async def delete_bookmark(book_id: int, bookmark_id: int) -> str:
        """Delete a bookmark from a book.

        The bookmark must be in the given book. The call fails with a 404
        error, and deletes nothing, when the bookmark is in another book or
        the book does not exist. Deleting a bookmark that does not exist
        succeeds without deleting anything.

        Args:
            book_id: The ID of the book the bookmark is in
            bookmark_id: The ID of the bookmark to delete
        """
        result = await client.delete_bookmark(book_id, bookmark_id)
        return json.dumps(result, indent=2, default=str)
