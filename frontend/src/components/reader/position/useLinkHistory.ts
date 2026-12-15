import type { EbookLocator } from '@/components/reader/engine/EbookReader.ts';
import { useRouter } from '@tanstack/react-router';
import { useCallback, useRef } from 'react';

interface ReaderPlace {
  bookId: number;
  locator: EbookLocator;
}

// History state outlives a reload, so an entry may hold a shape this code does not write.
const placeIn = (state: unknown): ReaderPlace | undefined => {
  const place = (state as { readerPlace?: Partial<ReaderPlace> } | null)?.readerPlace;
  return place?.bookId !== undefined && place.locator
    ? { bookId: place.bookId, locator: place.locator }
    : undefined;
};

const isSamePlace = (locator: EbookLocator, other: EbookLocator | null) =>
  JSON.stringify(locator) === JSON.stringify(other);

/**
 * Gives each link followed in the book a history entry, so Back returns to where it was followed from.
 * Each entry remembers the book's last place while current; a dialog's entry shares the one under it.
 */
export const useLinkHistory = (bookId: number) => {
  const { history } = useRouter();
  const hereRef = useRef<EbookLocator | null>(null);

  const record = useCallback(
    (locator: EbookLocator) => {
      hereRef.current = locator;
      // The unpatched method, beside the router's own keys: the router wraps
      // `window.history`'s copy to re-match the route, and a page turn changes no route.
      History.prototype.replaceState.call(
        window.history,
        { ...window.history.state, readerPlace: { bookId, locator } },
        ''
      );
    },
    [bookId]
  );

  const linkFollowed = useCallback(() => {
    if (hereRef.current) record(hereRef.current);
    history.push(history.location.href);
    // Pushed now rather than on the router's microtask, so the move the link
    // causes cannot be recorded into the entry it left.
    history.flush();
  }, [history, record]);

  /** A Back or Forward onto an entry that remembers another place than the book is at. */
  const onReturn = useCallback(
    (listener: (locator: EbookLocator) => void) => {
      const returnOnPop = () => {
        const place = placeIn(window.history.state);
        if (place?.bookId !== bookId || isSamePlace(place.locator, hereRef.current)) return;
        listener(place.locator);
      };
      window.addEventListener('popstate', returnOnPop);
      return () => window.removeEventListener('popstate', returnOnPop);
    },
    [bookId]
  );

  return { record, linkFollowed, onReturn };
};
