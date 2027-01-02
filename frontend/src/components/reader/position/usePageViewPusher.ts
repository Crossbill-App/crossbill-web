/**
 * Sends the Page Views of one book while the reader is open.
 *
 * Hand it every event of the open book, and it decides what to record and when
 * to send. A failed Push is swallowed: the reader is reading, and the Page Views
 * it carried go with the next Push.
 *
 * Nothing here resets when `bookId` changes: the shell is keyed by book, so a
 * different book is a different component with its own state.
 */
import type { PageViewPush } from '@/api/generated/model';
import { pushPageViews } from '@/api/generated/readium/readium.ts';
import { getAccessToken } from '@/api/token-manager.ts';
import { pageViewsUrl } from '@/components/reader/api/readiumUrls.ts';
import type { ShownPageView } from '@/components/reader/engine/EbookReader.ts';
import { pageViewLog, pageViewUpdates } from '@/components/reader/position/pageViews.ts';
import { useCallback, useEffect, useRef, useState } from 'react';

// A page turn is not a decision to stop reading, and someone flicking through a
// chapter would otherwise send a Push per page.
const PUSH_DEBOUNCE_MS = 5_000;

/** The first Page View of an opened book that is recorded: the one it opens at, or the first one turned to. */
type RecordsFrom = 'opening' | 'firstPageTurn';

/** Only a book being read has Page Views to record, and so a last Push to send. */
type Phase = 'notOpen' | 'awaitingTurn' | 'reading' | 'closed';

/** The Page Views of one book, sent as the reader goes. */
export const usePageViewPusher = (bookId: number, recordsFrom: RecordsFrom) => {
  const phaseRef = useRef<Phase>('notOpen');
  const timerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const [pageViews] = useState(pageViewLog);

  const send = useCallback(
    (departing: boolean) => {
      clearTimeout(timerRef.current);
      const taken = pageViews.take();
      if (taken.length === 0) return;
      const body: PageViewPush = { page_views: pageViewUpdates(taken, performance.now()) };
      // Only a Push that landed has delivered its Page Views.
      const giveBack = () => pageViews.giveBack(taken);
      if (!departing) {
        void pushPageViews(bookId, body).catch(giveBack);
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
    if (phaseRef.current !== 'reading') return;
    phaseRef.current = 'closed';
    pageViews.endCurrent();
    send(true);
  }, [send, pageViews]);

  const startReading = useCallback(() => {
    phaseRef.current = 'reading';
    pageViews.startRecording();
  }, [pageViews]);

  /** The book is on screen, for the first time or back from the back-forward cache. */
  const opened = useCallback(() => {
    if (phaseRef.current === 'awaitingTurn') return;
    if (phaseRef.current === 'notOpen' && recordsFrom === 'firstPageTurn') {
      phaseRef.current = 'awaitingTurn';
      return;
    }
    startReading();
  }, [recordsFrom, startReading]);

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
    // Closing the tab or reloading unmounts nothing, so the last Push is sent here.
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
    ({ pageView, isPageTurn }: ShownPageView) => {
      pageViews.pageViewShown(pageView);
      if (phaseRef.current === 'awaitingTurn' && isPageTurn) startReading();
      if (phaseRef.current !== 'reading') return;
      clearTimeout(timerRef.current);
      timerRef.current = setTimeout(() => send(false), PUSH_DEBOUNCE_MS);
    },
    [pageViews, send, startReading]
  );

  return { opened, pageViewShown };
};
