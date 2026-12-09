"""Highlight label MCP tools."""

import json

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from crossbill_mcp.client import CrossbillClient


def register_highlight_label_tools(server: FastMCP, client: CrossbillClient) -> None:
    """Register highlight-label tools with the MCP server."""

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    async def get_book_highlight_labels(book_id: int) -> str:
        """Get the colours a book's highlights are drawn in.

        Each colour comes with its highlight count, the book's own label for it,
        and the global label it falls back to when the book has none.

        Args:
            book_id: The ID of the book
        """
        result = await client.get_book_highlight_labels(book_id)
        return json.dumps(result, indent=2, default=str)

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    async def get_global_highlight_labels() -> str:
        """Get the global label of each of the nine KOReader highlight colours."""
        result = await client.get_global_highlight_labels()
        return json.dumps(result, indent=2, default=str)

    @server.tool()
    async def set_highlight_label(
        color: str, label: str, book_id: int | None = None
    ) -> str:
        """Name a highlight colour, in one book or globally.

        A book's label overrides the global label for that colour in that book.

        Args:
            color: One of yellow, orange, red, purple, blue, cyan, green, olive, gray
            label: The label text (1-255 characters)
            book_id: The book to label the colour in; omit to set the global label
        """
        result = await client.set_highlight_label(color, label, book_id)
        return json.dumps(result, indent=2, default=str)

    @server.tool()
    async def clear_highlight_label(color: str, book_id: int | None = None) -> str:
        """Remove a highlight colour's label, in one book or globally.

        A colour whose book label is removed falls back to its global label.

        Args:
            color: One of yellow, orange, red, purple, blue, cyan, green, olive, gray
            book_id: The book to remove the label from; omit to remove the global label
        """
        await client.clear_highlight_label(color, book_id)
        return json.dumps({"color": color, "book_id": book_id, "cleared": True})
