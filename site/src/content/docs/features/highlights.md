---
title: Highlights
description: How highlights get into Crossbill, and how you browse, filter, label and bookmark them.
---

A **highlight** is a passage you marked in the [web reader](../web-reader/) or
on your e-reader. It stores the passage and its position in the book. To write
about a highlight, use a [note](../notes/).

## Adding highlights

- In the [web reader](../web-reader/#highlighting), select a passage and
  highlight it.
- On your e-reader, the [KOReader plugin](../../getting-started/koreader-plugin/)
  uploads your highlights. Syncing a book again does not create duplicates.

If you delete a highlight on the e-reader, Crossbill keeps it and marks it
**Deleted on the e-reader**. It no longer syncs to your devices. If you delete
it in Crossbill, it is removed from Crossbill and all devices.

If you highlight the same passage again on the e-reader, Crossbill restores the
old highlight with its tags. It also restores flashcards and bookmarks if you
deleted the highlight on the e-reader. Deleting a highlight in Crossbill deletes
its flashcards and bookmarks for good.

## Browsing a book's highlights

Open a book and go to its **Highlights** tab. Highlights are grouped by chapter
in reading order. The chapter list shows how many highlights each chapter has.

You can:

- **Search** the book's highlights by text.
- **Sort** them newest or oldest first.
- **Filter** by one tag and one highlight label at a time. Click a chip again to
  clear the filter.
- On a phone, use the filter button at the bottom of the screen to reach
  chapters, tags and bookmarks.

Click a highlight to open it. In the highlight dialog you can:

- go to the previous or next highlight
- copy its text or a link to it
- add tags
- delete it
- see its linked notes and flashcards

The search on this tab matches words. To search all your books by meaning, use
[semantic search](../semantic-search/) in the app bar.

## Highlight colours and labels

Every highlight has a colour. A highlight from your e-reader keeps the colour
you used on the device. A **label** is the name you give a colour, such as
"Key idea" for yellow. A highlight has at most one label, which comes from
its colour.

Nine colours can have a label: yellow, orange, red, purple, blue, cyan, green,
olive and gray.

### Labels for one book

Click the coloured dot on a highlight to change its colour or to name its
colour. The label applies to every highlight of that colour in the book.

To name several colours at once, choose **Edit labels** in the book's
**Labels** list. The **Highlight labels** dialog lists each colour used in the
book with the number of highlights in it.

### Default labels for all books

A **global label** names a colour in every book that has no label of its own
for that colour. Go to **Settings → Highlight labels** and type a name next to
a colour. Clear the field to remove the global label.

In a book, a colour that uses a global label shows the note **Inherited from
your global labels** under its name field. Type a name there to give the book
its own label for that colour. Clear the book's label to use the global label
again.

Each user has their own global labels. You can also set them with the
`set_highlight_label` tool of the [MCP server](../../integrations/mcp-server/).

Labels work differently from [tags](../tags-and-organization/). You add tags
yourself, and a highlight can have many of them.

## Bookmarks

You can bookmark a highlight from its dialog. Bookmarks have
their own list, in book order, so you can quickly return to passages you use
often. Bookmarks do not affect reading progress.
