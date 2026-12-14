/**
 * Sends the Page Views of one book while the reader is open.
 *
 * Hand `opened` once the book is on screen and `pageViewShown` every Page View,
 * and it decides when to send. A failed write is swallowed: the reader is
 * reading, and the Page Views it carried go with the next write.
 *
 * Nothing here resets when `bookId` changes: the shell is keyed by book, so a
 * different book is a different component with its own state.
 */
import type { PageViewPush } from '@/api/generated/model';
import { postPageViews } from '@/api/generated/readium/readium.ts';
import { getAccessToken } from '@/api/token-manager.ts';
import { pageViewsUrl } from '@/components/reader/api/readiumUrls.ts';
import type { EbookPageText } from '@/components/reader/engine/EbookReader.ts';
import { pageViewLog, pageViewUpdates } from '@/components/reader/position/pageViews.ts';
import { useCallback, useEffect, useRef, useState } from 'react';

// A page turn is not a decision to stop reading, and someone flicking through a
// chapter would otherwise send a write per page.
const WRITE_DEBOUNCE_MS = 5_000;

/** The Page Views of one book, sent as the reader goes. */
export const usePageViewWriter = (bookId: number) => {
  // Whether the book is open and being read, so that a book that never came
  // up, or one already closed, is not closed again.
  const readingRef = useRef(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const [pageViews] = useState(pageViewLog);

  const send = useCallback(
    (departing: boolean) => {
      clearTimeout(timerRef.current);
      const batch = pageViews.take();
      if (batch.length === 0) return;
      const body: PageViewPush = { page_views: pageViewUpdates(batch, performance.now()) };
      // Only a write that landed has delivered its Page Views.
      const giveBack = () => pageViews.giveBack(batch);
      if (!departing) {
        void postPageViews(bookId, body).catch(giveBack);
        return;
      }
      // `keepalive` is the only kind of request a page is allowed to leave
      // behind, and the route is Bearer-only, so the token goes on by hand.
      const token = getAccessToken();
      void fetch(pageViewsUrl(bookId), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token && { Authorization: `Bearer ${token}` }),
        },
        body: JSON.stringify(body),
        keepalive: true,
      })
        .then((response) => {
          if (!response.ok) giveBack();
        })
        .catch(giveBack);
    },
    [bookId, pageViews]
  );

  const close = useCallback(() => {
    if (!readingRef.current) return;
    readingRef.current = false;
    pageViews.endCurrent();
    send(true);
  }, [send, pageViews]);

  /** The book is on screen: the Page Views it shows from here are recorded. */
  const opened = useCallback(() => {
    pageViews.startRecording();
    readingRef.current = true;
  }, [pageViews]);

  useEffect(() => {
    // Hiding the tab sends the ended Page Views; the one on screen only pauses.
    const flushIfHidden = () => {
      if (document.visibilityState !== 'hidden') {
        pageViews.shown();
        return;
      }
      pageViews.hidden();
      send(true);
    };
    document.addEventListener('visibilitychange', flushIfHidden);
    // Closing the tab or reloading unmounts nothing, so the last write is sent here.
    window.addEventListener('pagehide', close);
    // A page brought back from the back-forward cache was closed by its pagehide.
    const reopen = (event: PageTransitionEvent) => {
      if (event.persisted) opened();
    };
    window.addEventListener('pageshow', reopen);
    return () => {
      window.removeEventListener('pageshow', reopen);
      window.removeEventListener('pagehide', close);
      document.removeEventListener('visibilitychange', flushIfHidden);
      close();
    };
  }, [send, close, opened, pageViews]);

  /** A Page View on screen, which ends the one before it: sent once the turning stops. */
  const pageViewShown = useCallback(
    (pageView: EbookPageText | null) => {
      pageViews.pageViewShown(pageView);
      if (!readingRef.current) return;
      clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => send(false), WRITE_DEBOUNCE_MS);
    },
    [pageViews, send]
  );

  return { opened, pageViewShown };
};
