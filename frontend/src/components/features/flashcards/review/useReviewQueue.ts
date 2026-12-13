import { useGetDueFlashcards } from '@/api/generated/flashcards/flashcards.ts';
import type { DueFlashcard, PaginatedResponseDueFlashcard } from '@/api/generated/model';
import { useState } from 'react';

const PAGE_SIZE = 50;
const REFILL_AT = 5;

export interface QueuedFlashcard extends DueFlashcard {
  /** When the server answered with the flashcard, which is the moment its previews count from. */
  fetchedAt: number;
}

interface LoadedQueue {
  response: PaginatedResponseDueFlashcard;
  flashcards: QueuedFlashcard[];
}

const isComplete = (response: PaginatedResponseDueFlashcard) =>
  response.total <= response.items.length;

/** A complete response also drops the unreviewed flashcards it no longer lists: they left review elsewhere. */
const mergeResponse = (
  loaded: LoadedQueue | null,
  response: PaginatedResponseDueFlashcard,
  fetchedAt: number,
  removedIds: ReadonlySet<number>
): LoadedQueue => {
  const fresh = new Map(
    response.items.map((flashcard) => [flashcard.id, { ...flashcard, fetchedAt }])
  );
  const known = (loaded?.flashcards ?? [])
    .filter(
      (flashcard) =>
        fresh.has(flashcard.id) || removedIds.has(flashcard.id) || !isComplete(response)
    )
    .map((flashcard) => fresh.get(flashcard.id) ?? flashcard);
  const knownIds = new Set(known.map((flashcard) => flashcard.id));
  const added = [...fresh.values()].filter((flashcard) => !knownIds.has(flashcard.id));

  return { response, flashcards: [...known, ...added] };
};

/** Reviewed flashcards leave the due list, so the next page is the first page fetched again. */
export const useReviewQueue = (bookId: number | undefined) => {
  const query = useGetDueFlashcards(
    { ...(bookId === undefined ? {} : { book_id: bookId }), limit: PAGE_SIZE },
    { query: { gcTime: 0 } }
  );
  const [loaded, setLoaded] = useState<LoadedQueue | null>(null);
  const [removedIds, setRemovedIds] = useState<ReadonlySet<number>>(new Set());

  if (query.data && query.data !== loaded?.response) {
    setLoaded(mergeResponse(loaded, query.data, query.dataUpdatedAt, removedIds));
  }

  const remaining = (loaded?.flashcards ?? []).filter((flashcard) => !removedIds.has(flashcard.id));
  const unfetched = loaded ? loaded.response.total - loaded.response.items.length : 0;
  const hasMore = unfetched > 0;

  const remove = (flashcardId: number) => {
    setRemovedIds((ids) => new Set(ids).add(flashcardId));
    if (hasMore && remaining.length - 1 <= REFILL_AT) {
      void query.refetch();
    }
  };

  const restore = (flashcardId: number) =>
    setRemovedIds((ids) => new Set([...ids].filter((id) => id !== flashcardId)));

  return {
    current: remaining.length > 0 ? remaining[0] : null,
    position: removedIds.size + 1,
    total: removedIds.size + remaining.length + unfetched,
    isLoadError: remaining.length === 0 && query.isError && !query.isFetching,
    isDone:
      loaded !== null && remaining.length === 0 && !query.isError && !(hasMore && query.isFetching),
    retry: () => void query.refetch(),
    remove,
    restore,
  };
};
