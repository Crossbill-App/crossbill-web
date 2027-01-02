---
title: Semantic search
description: Search your highlights, notes and chapter digests by meaning, across all books and languages.
---

Semantic search finds content by **meaning**. A search for *attention* finds a
highlight about staying focused even if the highlight does not contain the word.
A search in one language also finds content in other languages.

Semantic search is optional. The search fields appear only after you set an
embedding provider. See [Turning it on](#turning-it-on).

## Searching all books

The search field in the app bar searches your whole library. Type a query and
press Enter. The search runs only when you press Enter, because each search
calls the embedding model.

**Books** whose title or author contains your query are listed first. These
match by text, so you can find a book by typing part of its title.

Below the books is one list of results, best match first. It contains:

- **Highlights**, with their book and chapter.
- **Notes**, with their title and the start of the body.
- **Chapters**, matched by their [chapter digest](../chapter-digests/).

Click a result to open it. You can also use the arrow keys to move through the
list, Enter to open a result, and Escape to close the list. On a narrow screen,
the app bar shows a search icon that opens the search in full screen.

Weak matches are left out, so a search with no good matches shows no results.

## Searching one book

Two tabs on a book page have their own search field:

- **Notes**: filters the notes by meaning. It works together with the kind and
  tag filters, and sorts the notes by best match.
- **Structure**: shows the chapters whose digest matches. Chapters without a
  digest do not show up.

## Asking the assistant

When you discuss a chapter or a comprehension question with the assistant, it
can search your highlights, notes and chapter digests by meaning. Ask, for
example, "What have I written about attention?".

The assistant searches the book you are discussing. To search further, ask it
to look in another book, in several books or in your whole library. It finds a
book by the title or author you mention, and asks you when several could match.

If your server [indexes the text of your books](#indexing-the-text-of-your-books),
the assistant can also search the books themselves. Ask, for example, "Where does
the author explain this?". A citation of book text opens the book in the web reader
at that place. If a book is not indexed, the assistant tells you that it cannot
search its text. The search covers the whole book, also the parts you have not read,
so an answer can spoil the plot of a novel.

For each message you send, it can search your own content three times and the text of
books three times. It does not search during a quiz.

What the assistant finds is sent to your AI provider, like the rest of the
discussion. When it looks for a book, it also gets the titles and authors of up
to 500 of your books. Each search query is sent to your embedding provider.

## Embedding your library

Crossbill embeds new content in the background. Highlights arriving from your
e-reader, writing or editing a [note](../notes/), and generating a
[chapter digest](../chapter-digests/) each start an embedding job. The
[background worker](../../getting-started/optional-components/#background-worker)
runs these jobs.

Content that existed before you turned on semantic search needs to be embedded
once. Go to **Settings → Background processes** and choose **Embed library**. The page shows the progress, and you can cancel the run. The
run skips content that is already embedded, so you can run it again after you
add more books.

## Turning it on

Semantic search is off until you set `EMBEDDING_PROVIDER`. These settings are
separate from the `AI_*` settings, so chapter digests and semantic search can
use different providers.

Local, with Ollama:

```
EMBEDDING_PROVIDER=ollama
EMBEDDING_MODEL_NAME=bge-m3
EMBEDDING_BASE_URL=http://localhost:11434/v1
```

Hosted, with OpenRouter, using your existing `OPENROUTER_API_KEY`:

```
EMBEDDING_PROVIDER=openrouter
EMBEDDING_MODEL_NAME=baai/bge-m3
```

`EMBEDDING_BASE_URL` is required for `ollama`. For `openrouter` it is optional
and defaults to `https://openrouter.ai/api/v1`.

Semantic search also needs PostgreSQL with the `vector` extension, version 0.8
or newer. The `docker-compose.yml` uses the `pgvector/pgvector:pg18` image,
which includes it.

Crossbill stores vectors with 1024 dimensions, which is what `bge-m3` produces.
Switching to a model with a different size requires a database migration and
embedding the whole library again. Choose the model before you embed your
library.

## Indexing the text of your books

Crossbill can also index the full text of every book, so that the
[assistant](#asking-the-assistant) can search it. This is off by default. To turn it
on, set an embedding provider and:

```
BOOK_TEXT_INDEX_ENABLED=true
```

:::caution
The whole text of every book of every user is then sent to your embedding provider. A
hosted provider may charge for it. With Ollama, the text stays on your own machine.
:::

The index is built in the background, one book at a time, when Crossbill starts and
when a book is added. This can take hours for a large library on a slow machine. If you
restart Crossbill, it continues with the books that are left. If you change the
embedding model, Crossbill indexes every book again.
