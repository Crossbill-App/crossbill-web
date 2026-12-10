# ADR-0005: A highlight has a colour and a drawing style; a label names a colour

- **Status:** Accepted
- **Date:** 2026-12-10
- **Applies to:** `backend/`, `frontend/`, `mcp-server/`
- **Resolves:** #1221 (part of #1138). The model shipped in #1222 (PR #1226)
  and #1223 (PR #1232)

## Context

Before migrations 114 and 115, one table, `highlight_styles`, held two
concepts:

- **How a highlight was drawn.** A highlight pointed at a style row through
  `highlights.highlight_style_id`, and that row's `device_color` and
  `device_style` were the only record of its colour and drawing style.
- **What a colour or drawing style meant.** A row could carry a `label` and a
  `ui_color`, the colour Crossbill showed it in.

A label could sit at six levels: a book or global, crossed with colour and
drawing style together, colour only, or drawing style only. To express the
levels, `book_id`, `device_color` and `device_style` were all nullable. Keeping
them consistent took seven partial unique indexes: one per level, and a seventh
for a book's row with neither colour nor drawing style. `label` and `ui_color`
were nullable too, so a row could say nothing.

`HighlightStyleResolver` found a highlight's label by walking seven steps in
Python over all of a user's style rows:

1. the highlight's own row (book, colour and drawing style)
2. the book's colour-only row
3. the book's drawing-style-only row
4. the global row for the colour and drawing style
5. the global colour-only row
6. the global drawing-style-only row
7. no label

The model was hard to reason about, as a concept and in code, and most of it
served cases nobody used.

### Evidence

Counted on a production clone on #1138: one user, 35 books with style rows.

| Level | Rows | With a label | With `ui_color` |
| --- | --- | --- | --- |
| Book, colour and drawing style | 57 | 6 | 2 |
| Book, neither colour nor drawing style | 10 | 0 | 0 |
| Any global level | 0 | 0 | 0 |
| Book, colour only or drawing style only | 0 | 0 | 0 |

- **Two of the seven kinds of row were in use**, and one of the two carried no
  labels.
- **Every label was per book**, and the same colour meant different things in
  different books.
- **One drawing style was in use**: `lighten`.
- **`ui_color` was unused in effect.** Both stored values equalled the default
  for their colour.
- Six highlights had no style row, and so no colour.

## Decision

**A highlight carries its own colour and drawing style. A label names a colour,
in one book or globally.** The glossary defines Colour, Drawing Style and Label
accordingly, and retires Highlight Style.

**The resolution rule:** a highlight's label is its book's label for its
colour, else the user's global label for that colour.

### Two concepts, two homes

| Where | What |
| --- | --- |
| `highlights.color`, `highlights.drawing_style` | How the highlight is drawn. Both `NOT NULL`, defaulting to `gray` and `lighten` |
| `highlight_labels (user_id, book_id, color, label)` | A label. `book_id` is `NULL` for a global label, `label` is `NOT NULL` |

Two partial unique indexes replace the seven: `(user_id, book_id, color)` where
the row has a book, and `(user_id, color)` where it has none.
`highlight_styles`, `highlights.highlight_style_id` and `ui_color` are gone.

The defaults are `DEFAULT_COLOR` and `DEFAULT_DRAWING_STYLE` in
`domain/reading/entities/highlight.py`. `Highlight.create` applies them for
e-reader sync and the Web Reader alike, and the ORM column defaults and
migration 114 import the same constants.

The rule lives in `effective_labels` in
`domain/reading/value_objects/highlight_label.py`. Read models reach it through
`LabelResolutionService`, as ADR-0001's rule 1 asks.

### The drawing style plays no part in labels

A highlight still stores its drawing style, because the e-reader needs it back
when it pulls the highlight. No label depends on it.

### The display colour is fixed

`display_color_for` in the same value-object module maps each colour to the hex
colour the app draws it in. A user cannot change it.

### Nine labelable colours

`LabelableColor` lists KOReader's nine colours: yellow, orange, red, purple,
blue, cyan, green, olive and gray. Setting a label and recolouring a highlight
in Crossbill accept only those and answer 422 for anything else. Sync stores
whatever colour string the e-reader sends. A colour outside the nine shows in a
neutral colour and has no label until it joins the set.

### Recolouring and sync

- **Recolouring a highlight sets that highlight's colour.** Its label follows
  from the rule. The highlight keeps its drawing style unless the request names
  another.
- **A newer edit from an e-reader replaces the stored colour and drawing style
  only with values it carries.** An edit that names no colour leaves the stored
  one in place.

### API keyed by colour

| Method and path | Does |
| --- | --- |
| `GET /books/{id}/highlight-labels` | The colours the book's live highlights use, each with a count, the book's label and the global label |
| `PUT /books/{id}/highlight-labels/{color}` | Sets the book's label for the colour |
| `DELETE /books/{id}/highlight-labels/{color}` | Clears it, so the colour falls back to the global label |
| `GET /highlight-labels` | The nine colours, each with its global label or `null` |
| `PUT /highlight-labels/{color}` | Sets the global label |
| `DELETE /highlight-labels/{color}` | Clears the global label |

The MCP server follows with `set_highlight_label` and `clear_highlight_label`,
each taking a colour and an optional book. The KOReader plugin calls none of
these endpoints, and the request and response schemas of `/highlights/sync`
and `/ereader/*` did not change, so the plugin's minimum version stays.

### Migration

Migration 114 copied each highlight's colour and drawing style from its style
row onto the highlight. A highlight with no style row, or with a row that left
a value unset, took the default.

Migration 115 moved the labels:

| `highlight_styles` row | Becomes |
| --- | --- |
| A label and one of the nine colours, with or without a drawing style | The label for that scope (book or global) and colour |
| Several rows on the same scope and colour | The colour-only row wins, else the row with the most live highlights, else the lowest id |
| A label and a drawing style, no colour | Dropped, counted in the log |
| A label, neither colour nor drawing style | Dropped, counted in the log |
| A label on a colour outside the nine | Dropped, counted in the log |
| No label, or only whitespace | No label row |
| `ui_color` | Dropped |

## Where the shipped work differs from #1138

The comment on #1138 is the agreed target. The code departs from it in these
places, and the code is what this ADR records.

- **Migration 115 drops two more kinds of label** than the mapping on #1138
  lists: a label on a colour outside the nine, and a label on a row with
  neither colour nor drawing style. PR #1232 found neither in the copy of real
  data it ran the migration on.
- **Sync changed.** #1138 said sync behaviour stays as it was. Before #1232, a
  newer edit from an e-reader that carried no colour reset the highlight to the
  default. It now keeps the stored colour and drawing style.
- **Recolouring keeps the drawing style** when the request names none. It used
  to fall back to `lighten`.

## Alternatives considered

- **Keep the drawing style as something a label can depend on.** Rejected: one
  drawing style was in use, and no label was set for a drawing style alone.
- **Global labels only.** Rejected: every label in use was per book, and the
  same colour meant different things in different books.
- **Keep one table and prune its levels.** Rejected: the table would still hold
  two concepts, and a highlight would still need a row in it to have a colour.
- **A row that says "no label in this book".** Rejected: it needs a nullable or
  empty label, and then a row can again mean nothing. See the consequences.

## Consequences

**Good**

- Each row means one thing. A label row always has a label, and a highlight
  always has a colour and a drawing style.
- The resolution rule fits in one sentence, and two indexes guard it.
- A highlight knows how it is drawn without a join.

**Costs**

- **Colour is `NOT NULL` and defaults to gray.** A highlight made without a
  colour is indistinguishable from one drawn in gray, and takes gray's label.
  The six highlights without a style row in the measured data are in this
  case. `GET /ereader/books/{id}/highlights` answers `gray` and `lighten` for
  such a highlight where it answered `null`, and PR #1226 notes that the
  e-reader then draws it gray after a pull.
- **Drawing-style-only labels are dropped.** A label that named a drawing style
  and no colour has no colour to move to. The migration counts the ones it
  drops in its log. The measured data held none.
- **A book cannot say "no label" for a colour that has a global label.**
  Clearing a book's label deletes the row, and the colour falls back to the
  global label. The only way to differ from the global label is to set another.
- **The nine labelable colours are a closed set, while sync stores any
  string.** A highlight can hold a colour that takes no label and no place in
  the recolouring choices. Supporting a new e-reader colour means adding it to
  `LabelableColor` and to the display-colour map.
- **The API is keyed by colour, not by row id.** Clients of the old endpoints
  broke: `PATCH /highlight-labels/{style_id}` and
  `POST /highlight-labels/global` are gone, and the MCP tools
  `update_highlight_label` and `create_global_highlight_label` with them.
- **`ui_color` is gone.** A user can no longer choose the colour a label shows
  in.
- **The downgrade of migration 115 restores the old table empty.** Labels do
  not go back.

**Open, tracked elsewhere**

- **#1224**: the book label dialog reworked for per-colour labels.
- **#1225**: a Settings section for global labels.
