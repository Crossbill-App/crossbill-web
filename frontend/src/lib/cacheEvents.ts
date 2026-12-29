import {
  getGetBookDetailsQueryKey,
  getGetBooksQueryKey,
  getGetRecentBooksQueryKey,
} from '@/api/generated/books/books.ts';
import { getGetBookDigestsQueryKey } from '@/api/generated/digest/digest.ts';
import {
  getGetBooksWithDueFlashcardsQueryKey,
  getGetDueFlashcardsQueryKey,
} from '@/api/generated/flashcards/flashcards.ts';
import { getGetBookHighlightLabelsQueryKey } from '@/api/generated/highlight-labels/highlight-labels.ts';
import { getSearchBookHighlightsQueryKey } from '@/api/generated/highlights/highlights.ts';
import { getGetActiveBookDigestBatchQueryKey } from '@/api/generated/jobs/jobs.ts';
import { getGetNoteQueryKey, getGetNotesForBookQueryKey } from '@/api/generated/notes/notes.ts';
import {
  getGetActiveBackfillQueryKey,
  getRelatedContentQueryKey,
} from '@/api/generated/semantic/semantic.ts';
import { getGetTagsQueryKey } from '@/api/generated/tags/tags.ts';
import { useQueryClient, type QueryKey } from '@tanstack/react-query';
import { useMemo } from 'react';

const dueFlashcardsKeys = (): QueryKey[] => [
  getGetDueFlashcardsQueryKey(),
  getGetBooksWithDueFlashcardsQueryKey(),
];

/**
 * Cache invalidation expressed as domain events rather than query keys.
 *
 * Mutations say what changed — `noteChanged`, `tagsChanged` — and this module
 * decides which queries that invalidates. Callers do not name query keys, so
 * the set of queries affected by a change lives in one place instead of being
 * restated, and diverging, at each mutation site.
 *
 * Keys always come from the generated getters. A hand-written key silently
 * matched nothing for months (see the books list after deleting a book), which
 * is the failure this module exists to make unrepeatable.
 *
 * Not for optimistic updates, cache seeding or write-through: those legitimately
 * reach for `setQueryData` at their call site, and describing them as events
 * would misrepresent what they do.
 */
export const useCacheEvents = () => {
  const queryClient = useQueryClient();

  return useMemo(() => {
    const invalidate = (...keys: QueryKey[]) => {
      for (const queryKey of keys) {
        void queryClient.invalidateQueries({ queryKey });
      }
    };

    const drop = (...keys: QueryKey[]) => {
      for (const queryKey of keys) {
        queryClient.removeQueries({ queryKey });
      }
    };

    return {
      /** A book's own record changed — title, reading stage, rating, cover, highlights. */
      bookChanged: (bookId: number) =>
        invalidate(
          getGetBookDetailsQueryKey(bookId),
          getGetBooksQueryKey(),
          getGetRecentBooksQueryKey(),
          getGetBooksWithDueFlashcardsQueryKey()
        ),

      /** A book was opened, which reorders the recent-books list and a library sorted by activity. */
      bookViewed: () => invalidate(getGetBooksQueryKey(), getGetRecentBooksQueryKey()),

      /** A book was added or removed, so every listing of books is affected. */
      booksListChanged: () =>
        invalidate(getGetBooksQueryKey(), getGetRecentBooksQueryKey(), ...dueFlashcardsKeys()),

      /** A tag or tag group changed. Book details carries the book's tag list too. */
      tagsChanged: (bookId: number) =>
        invalidate(getGetBookDetailsQueryKey(bookId), getGetTagsQueryKey(bookId)),

      /**
       * A note was created, edited, or had its links changed.
       *
       * Pass `noteId` when the note already exists, so the open detail view
       * refreshes too. Omit it after creating a note, whose detail is not cached
       * yet.
       */
      noteChanged: (bookId: number, noteId?: number) =>
        invalidate(
          getGetNotesForBookQueryKey(bookId),
          ...(noteId === undefined ? [] : [getGetNoteQueryKey(noteId)])
        ),

      /**
       * A note was hard-deleted. Its detail is dropped, not invalidated: on a
       * failed refetch React Query keeps the last data, so any other view
       * holding it would keep rendering the deleted note.
       */
      noteDeleted: (bookId: number, noteId: number) => {
        drop(getGetNoteQueryKey(noteId));
        invalidate(getGetNotesForBookQueryKey(bookId));
      },

      /**
       * A flashcard was created, edited, deleted, suspended or unsuspended.
       *
       * Flashcards are counted in book details wherever they came from, and the due
       * list spans every book. Pass `noteId` for a flashcard belonging
       * to a note, whose detail embeds its own flashcard list.
       *
       * The notes list embeds each note's flashcards too, and is refreshed whether or
       * not a `noteId` is given: a missed invalidation there shows up as a flashcard
       * vanishing from a note when its dialog is reopened, which is far more
       * expensive than refetching one small list.
       */
      flashcardsChanged: (bookId: number, noteId?: number) =>
        invalidate(
          getGetBookDetailsQueryKey(bookId),
          getGetNotesForBookQueryKey(bookId),
          ...dueFlashcardsKeys(),
          ...(noteId === undefined ? [] : [getGetNoteQueryKey(noteId)])
        ),

      /** Due flashcards were rated, which changes every due count. */
      dueFlashcardsReviewed: () => invalidate(...dueFlashcardsKeys()),

      /** A digest was generated or answered for a chapter. */
      digestChanged: (bookId: number) =>
        invalidate(getGetBookDigestsQueryKey(bookId), getRelatedContentQueryKey()),

      /** A book digest batch reached a terminal state, so its output is ready. */
      bookDigestBatchFinished: (bookId: number) =>
        invalidate(getGetBookDigestsQueryKey(bookId), getGetActiveBookDigestBatchQueryKey(bookId)),

      /** A book digest batch was cancelled; no new digests exist. */
      bookDigestBatchCancelled: (bookId: number) =>
        invalidate(getGetActiveBookDigestBatchQueryKey(bookId)),

      /**
       * The embedding backfill started, ended or was cancelled.
       *
       * One event rather than the book digest batch's pair: nothing caches embedded
       * content — search is fetched on demand — so only the "is one running"
       * query is ever affected.
       */
      embeddingBackfillChanged: () => invalidate(getGetActiveBackfillQueryKey()),

      /**
       * The user asked for a full refresh, by pulling the page down.
       *
       * The one event that names no key at all: nothing specific changed, the
       * whole cache is simply suspect. The promise settles once the active
       * refetches do, so the caller can keep a spinner up until then.
       */
      refreshRequested: () => queryClient.invalidateQueries(),

      /**
       * A highlight was made. The promise settles once the book's details have refetched.
       *
       * Its labels too: they list the colours the book's highlights use, with counts.
       */
      highlightCreated: (bookId: number) => {
        invalidate(getGetBookHighlightLabelsQueryKey(bookId));
        return queryClient.invalidateQueries({ queryKey: getGetBookDetailsQueryKey(bookId) });
      },

      /** A colour was named or its name cleared. Book details embeds labels. */
      highlightLabelsChanged: (bookId: number) =>
        invalidate(getGetBookDetailsQueryKey(bookId), getGetBookHighlightLabelsQueryKey(bookId)),

      /**
       * A colour was named, or its name cleared, for every book at once.
       *
       * The whole cache, like a requested refresh: a global label is the
       * fallback in each book's labels and on every highlight served anywhere
       * — book details, recent captures, search — and no key spans all books.
       */
      globalHighlightLabelsChanged: () => void queryClient.invalidateQueries(),

      /**
       * One highlight was filed under another colour.
       *
       * The labels too, not only the highlight: the colour it moved to may be
       * new to the book, and both colours' counts have changed.
       */
      highlightColorChanged: (bookId: number) =>
        invalidate(getGetBookDetailsQueryKey(bookId), getGetBookHighlightLabelsQueryKey(bookId)),

      /**
       * A highlight or a chapter was starred or unstarred. Search results show Stars too.
       *
       * Resolves once what is on screen has refetched, so the star button can
       * stay disabled until it shows the new state.
       */
      starChanged: (bookId: number) =>
        Promise.all([
          queryClient.invalidateQueries({ queryKey: getGetBookDetailsQueryKey(bookId) }),
          queryClient.invalidateQueries({ queryKey: getSearchBookHighlightsQueryKey(bookId) }),
        ]),
    };
  }, [queryClient]);
};
