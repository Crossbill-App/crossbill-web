import type { PageViewUpdate } from '@/api/generated/model';
import type { EbookPageText } from '@/components/reader/engine/EbookReader.ts';

/** A Page View that has ended, timed on `performance.now()`. */
export interface PageView extends EbookPageText {
  shownAt: number;
  durationMs: number;
}

interface OpenPageView {
  text: EbookPageText;
  shownAt: number;
  countedMs: number;
  /** Null while the tab is hidden. */
  countingSince: number | null;
}

/**
 * The Page Views of an open book: the one on screen, and the ended ones no Push
 * has delivered yet.
 */
export const pageViewLog = () => {
  let latestPageView: EbookPageText | null = null;
  let isRecording = false;
  let isHidden = document.visibilityState === 'hidden';
  let current: OpenPageView | null = null;
  let undelivered: PageView[] = [];

  const begin = (pageView: EbookPageText | null) => {
    const now = performance.now();
    current = pageView && {
      text: pageView,
      shownAt: now,
      countedMs: 0,
      countingSince: isHidden ? null : now,
    };
  };

  const endCurrent = () => {
    if (!current) return;
    const { text, shownAt, countedMs, countingSince } = current;
    const runningMs = countingSince === null ? 0 : performance.now() - countingSince;
    undelivered.push({ ...text, shownAt, durationMs: countedMs + runningMs });
    current = null;
  };

  return {
    /** Remembered before the book is on screen, so recording can start from it. */
    pageViewShown: (pageView: EbookPageText | null) => {
      latestPageView = pageView;
      if (!isRecording) return;
      endCurrent();
      begin(pageView);
    },
    startRecording: () => {
      isRecording = true;
      begin(latestPageView);
    },
    endCurrent,
    hidden: () => {
      isHidden = true;
      if (!current || current.countingSince === null) return;
      current.countedMs += performance.now() - current.countingSince;
      current.countingSince = null;
    },
    shown: () => {
      isHidden = false;
      if (current && current.countingSince === null) current.countingSince = performance.now();
    },
    /** The ended Page Views, which are the caller's to deliver or give back. */
    take: (): PageView[] => {
      const taken = undelivered;
      undelivered = [];
      return taken;
    },
    /** The Page Views of a failed Push, kept for the next one ahead of anything newer. */
    giveBack: (pageViews: PageView[]) => {
      undelivered = [...pageViews, ...undelivered];
    },
  };
};

/** Page Views as a Push sends them, their times as offsets from `sentAt`. */
export const pageViewUpdates = (pageViews: PageView[], sentAt: number): PageViewUpdate[] =>
  pageViews.map(({ start, end, shownAt, durationMs }) => ({
    start,
    end,
    shown_ms_before_send: Math.round(sentAt - shownAt),
    duration_ms: Math.round(durationMs),
  }));
