# Crossbill MCP Server

Model Context Protocol (MCP) server that exposes the Crossbill reading companion's REST API to AI assistants like Claude.

## Features

- Browse and search your book library
- Read chapter content from EPUB files
- Search and annotate highlights
- Tag highlights, and manage a book's tags and tag groups
- Create, update, and delete flashcards
- Star highlights and chapters
- View reading sessions
- Track a book's reading stage and its four-question reflection
- Search the library: highlights, notes, and chapter digests by meaning, books by name
- Create, read, update, and delete markdown notes
- Generate chapter digests and AI flashcard suggestions
- Delete books and highlights, behind a confirmation prompt the server enforces

## Installation

```bash
cd mcp-server
pip install -e .
```

## Configuration

Set the following environment variables:

| Variable             | Description                   | Example                 |
| -------------------- | ----------------------------- | ----------------------- |
| `CROSSBILL_URL`      | Base URL of the Crossbill API | `http://localhost:8000` |
| `CROSSBILL_EMAIL`    | Login email                   | `user@example.com`      |
| `CROSSBILL_PASSWORD` | Login password                |                         |

## Usage

### Claude Desktop

Add to your Claude Desktop configuration (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "crossbill": {
      "command": "crossbill-mcp",
      "env": {
        "CROSSBILL_URL": "http://localhost:8000",
        "CROSSBILL_EMAIL": "your-email",
        "CROSSBILL_PASSWORD": "your-password"
      }
    }
  }
}
```

### Claude Code

Add to your Claude Code MCP settings:

```json
{
  "mcpServers": {
    "crossbill": {
      "command": "crossbill-mcp",
      "env": {
        "CROSSBILL_URL": "http://localhost:8000",
        "CROSSBILL_EMAIL": "your-email",
        "CROSSBILL_PASSWORD": "your-password"
      }
    }
  }
}
```

Can also be added by command:

```
claude mcp add crossbill -e CROSSBILL_URL=http://localhost:8000 -e CROSSBILL_EMAIL=user@example.com -e CROSSBILL_PASSWORD='password' -- crossbill-mcp
```

### Direct

```bash
export CROSSBILL_URL=http://localhost:8000
export CROSSBILL_EMAIL=your-email
export CROSSBILL_PASSWORD=your-password
crossbill-mcp
```

## Deleting data

Two tools throw content away rather than change it:

- **delete_book** - Delete a book with all its chapters and highlights. A hard delete: syncing the book from an e-reader again recreates it, but the notes, flashcards, tags and digests Crossbill kept alongside it are gone
- **delete_highlights** - Delete highlights from a book. The deletion sticks, so later syncs of that book will not bring them back

Neither one deletes anything on the assistant's say-so. Before touching the API, the server asks you to confirm through MCP elicitation, spelling out what is about to go: the book's title and how many chapters and highlights it holds, or how many highlights and from which book. Only an explicit yes goes through; declining or dismissing the prompt leaves everything in place.

The prompt comes from the server, not from the assistant, so it cannot be talked around. If your MCP client does not support elicitation, the deletion is refused outright and you are pointed at the Crossbill web UI instead — a client that cannot ask you is a client that cannot delete.

Every deletion tool in the server (these two plus `delete_note`, `delete_flashcard`, `delete_tag` and `delete_tag_group`) is annotated `destructiveHint: true`, which clients can use to treat them differently from the rest. If you allowlist the whole Crossbill server in Claude Code, keep the delete tools behind a prompt:

```json
{
  "permissions": {
    "ask": ["mcp__crossbill__delete_*"]
  }
}
```

## Available Tools

### Books

- **list_books** - List books with optional search and pagination
- **get_book** - Get detailed book info with chapters and highlights
- **get_recent_books** - Get the books last opened or synced, most recent first
- **set_reading_stage** - Set a book's manual reading stage (`to_read`, `skimming`, `reading`, `finished`, `reflected`, `did_not_finish`), or clear it so the book has no stage
- **set_book_rating** - Rate a book from 0.5 to 5 stars in half steps, or clear its rating
- **star_chapter** - Star a chapter
- **unstar_chapter** - Unstar a chapter
- **delete_book** - Delete a book with all its chapters and highlights, after asking you to confirm (see [Deleting data](#deleting-data))

### Highlights

- **get_highlights** - Get highlights from a book, optionally filtered by search
- **update_highlight_note** - Add or update a note on a highlight, or clear it by omitting the note
- **tag_highlight** - Add a tag to a highlight
- **untag_highlight** - Remove a tag from a highlight
- **star_highlight** - Star a highlight
- **unstar_highlight** - Unstar a highlight
- **delete_highlights** - Delete one or more highlights from a book, after asking you to confirm (see [Deleting data](#deleting-data))

### Highlight Labels

- **get_book_highlight_labels** - Get the colours a book's highlights use, each with its count, book label and global label
- **get_global_highlight_labels** - Get the global label of each of the nine KOReader colours
- **set_highlight_label** - Name a colour, in one book or globally
- **clear_highlight_label** - Remove a colour's label, in one book or globally

### Flashcards

- **get_flashcards** - Get all flashcards for a book
- **create_flashcard** - Create a flashcard, optionally naming its source: a `highlight_id`, `note_id`, or `chapter_id` (give at most one)
- **update_flashcard** - Update a flashcard's question and/or answer
- **delete_flashcard** - Delete a flashcard

The three suggestion tools below require an AI provider configured on the Crossbill server; without one they report that AI features are not enabled. They only suggest question/answer pairs — nothing is saved until you pass one to `create_flashcard`.

- **suggest_flashcards_for_chapter** - Suggest flashcards from a chapter's digest (the chapter must already have one)
- **suggest_flashcards_for_highlight** - Suggest flashcards from a highlight's text
- **suggest_flashcards_for_note** - Suggest flashcards from a note and its linked highlights

### Reading

- **get_reading_sessions** - Get reading sessions for a book, with `limit` and `offset` for paging
- **get_chapter_content** - Get full text content of a chapter from the EPUB

### Chapter Digests

A digest is an AI-written study aid for one chapter: a summary, a list of keypoints, and comprehension questions with answers. Generating one requires an AI provider configured on the Crossbill server; without one, `generate_chapter_digest` and `generate_book_digests` report that AI features are not enabled.

- **get_chapter_digest** - Get a chapter's existing digest, or a note that it has none yet
- **generate_chapter_digest** - Generate one chapter's digest synchronously; this makes an AI call and can take tens of seconds
- **answer_digest_question** - Record the user's answer to one question, by its zero-based index into the digest's questions
- **get_book_digests** - Get every chapter digest a book has
- **generate_book_digests** - Enqueue digest generation for all of a book's chapters as a background job batch
- **get_digest_generation_status** - Get the active book digest batch for a book, for polling progress
- **get_job_batch** - Get any job batch by ID, with its status and progress counts
- **cancel_job_batch** - Cancel a job batch and abort the jobs in it that have not run yet

### Search

`find_related` requires an embedding provider configured on the Crossbill server, and reports that it is not enabled without one. `search_library` still matches books by title and author, and answers with its ranked groups empty.

- **search_library** - Search the whole library from one query: highlights, notes, and chapter digests ranked by semantic similarity, plus a `books` group matched by title or author rather than by meaning. Optionally scoped to one book, which drops the books group. Results are grouped by content type, with `limit` applied per group.
- **find_related** - Find content similar to an existing item, named by `content_type` (`note`, `highlight`, or `digest`) and `content_id`. The ranked half of `search_library`'s response shape.

### Notes

Notes are markdown documents that belong to a book and can be linked to that book's chapters and highlights, and to tags. A note may carry an optional `kind`: `character`, `term`, `concept`, `gist`, `reflection`, or `other`.

- **create_note** - Create a note in a book from a title and markdown body, optionally with a kind and links to chapters, highlights, and tags
- **get_note** - Get one note with its linked chapters, highlights, tags, and flashcards
- **get_book_notes** - List a book's notes, optionally filtered by `kind`, `chapter_id`, `highlight_id`, or `tag_id` (filters combine)
- **update_note** - Replace a note's fields and links in full. Anything omitted is cleared, so fetch the note with `get_note` first and resend everything you want to keep
- **delete_note** - Delete a note and its links

### Tags

Tags belong to one book and can be added to that book's highlights and notes. A tag group is an optional folder gathering related tags; a tag outside every group has a null `tag_group_id`.

- **get_book_tags** - Get every tag of a book, with the group each one belongs to
- **create_tag** - Create a tag in a book (to tag a highlight, use `tag_highlight`, which creates the tag by name when needed)
- **update_tag** - Rename a tag and/or move it into or out of a tag group
- **delete_tag** - Delete a tag, which also removes it from every highlight carrying it
- **create_or_rename_tag_group** - Create a tag group, or rename an existing one by passing its `tag_group_id`
- **delete_tag_group** - Delete a tag group, leaving the tags in it ungrouped

### Reflection

A book's reflection is its answers to four fixed questions: what is it about, what does it say, do I agree, so what. An answer is not text but a reference to the note holding that answer's markdown, so answering means writing a note first and passing its ID. The reflection also links the book's term and concept notes.

- **get_book_reflection** - Get a book's reflection; every book has one, unanswered questions are null
- **update_book_reflection** - Replace a reflection in full. Anything omitted is cleared, so fetch it with `get_book_reflection` first and resend everything you want to keep; a note may fill only one role, one answer or one linked note
