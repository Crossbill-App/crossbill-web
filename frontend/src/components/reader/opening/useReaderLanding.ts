/**
 * Where one book should open: the place this open is a jump to, or else the
 * place the reader last got to, on whatever device they were reading.
 *
 * The reconciliation against this publication's own position list belongs to
 * the engine (`ReadiumReader.landingFor`); this only fetches the answer and
 * holds it still.
 */
import { useGetHighlightLocator } from '@/api/generated/highlights/highlights.ts';
import type {
  ChapterWithHighlights,
  HighlightLocatorResponse,
  RangeLocatorResponse,
  ReadingPositionResponse,
} from '@/api/generated/model';
import { useGetRangeLocator, useGetReadingPosition } from '@/api/generated/readium/readium.ts';
import {
  fromCaretLocatorSchema,
  fromLocatorSchema,
  fromWebReaderLocator,
} from '@/components/reader/api/apiLocators.ts';
import type { EbookLocator } from '@/components/reader/engine/EbookReader.ts';
import { LOCATORS_QUERY } from '@/components/reader/highlights/highlightLocatorsQuery.ts';
import {
  chapterHintForChapter,
  chapterHintForHighlight,
  type ChapterHint,
} from '@/components/reader/opening/jumpFallback.ts';
import { useState } from 'react';

/** What an open of a book is a jump to, where the address names a place at all. */
export type ReaderTarget =
  { kind: 'highlight'; id: number } | { kind: 'chapter'; id: number } | CitedRangeTarget;

/** A Cited Range, by the xpoints it starts and ends at. */
export interface CitedRangeTarget {
  kind: 'citedRange';
  startXpoint: string;
  endXpoint: string;
}

/** The place the address names, a highlight taking precedence where it somehow names both. */
export const targetOf = (highlightId?: number, chapterId?: number): ReaderTarget | null => {
  if (highlightId !== undefined) return { kind: 'highlight', id: highlightId };
  return chapterId === undefined ? null : { kind: 'chapter', id: chapterId };
};

/** Where a book opens is asked afresh on every open, never taken from this tab's cache. */
const LANDING_QUERY = {
  // Opening at the beginning is the failure mode, which is the wrong place to
  // spend a retry budget when the book is what the reader came for.
  retry: false,
  staleTime: 0,
  // Not merely belt and braces with `staleTime`: on a second open in the same
  // tab a cached answer comes back as settled data and the latch below takes it
  // before the refetch lands, so the laptop would reopen where the laptop left
  // off rather than where the phone did.
  gcTime: 0,
  // Against the app's `'always'`: where a book opens is settled the moment it
  // opens, so a focus refetch could only spend a request nobody will use.
  refetchOnWindowFocus: false,
} as const;

export interface ReaderLanding {
  /** Where to open the book, or `null` to start at the beginning. */
  locator: EbookLocator | null;
  /** For a jump, the chapter to fall back to where the passage cannot be reached. */
  chapter: ChapterHint | null;
  /** The Cited Range to mark; null for any other landing, and for a range with no single Locator. */
  citedRange: EbookLocator | null;
}

const AT_THE_START: ReaderLanding = { locator: null, chapter: null, citedRange: null };

// No locator is an ordinary book nobody has read, which is not worth a word. A
// query that errored arrives here too.
const landingFrom = (readingPosition: ReadingPositionResponse | undefined): ReaderLanding => ({
  ...AT_THE_START,
  locator: readingPosition?.locator ? fromWebReaderLocator(readingPosition.locator) : null,
});

const citedRangeLanding = (answer: RangeLocatorResponse | undefined): ReaderLanding => {
  if (!answer) return AT_THE_START;
  if (answer.extent === 'start') {
    return { ...AT_THE_START, locator: fromCaretLocatorSchema(answer.locator) };
  }
  const locator = fromLocatorSchema(answer.locator);
  return { ...AT_THE_START, locator, citedRange: locator };
};

// A chapter has nothing to ask the server for: the book boots at the beginning
// and the walk to the chapter's own place in the contents finishes the landing.
const jumpFrom = (
  target: Exclude<ReaderTarget, CitedRangeTarget>,
  chapters: ChapterWithHighlights[],
  highlightLocator: HighlightLocatorResponse | undefined
): ReaderLanding =>
  target.kind === 'chapter'
    ? { ...AT_THE_START, chapter: chapterHintForChapter(chapters, target.id) }
    : {
        ...AT_THE_START,
        locator: highlightLocator?.locator ? fromLocatorSchema(highlightLocator.locator) : null,
        chapter: chapterHintForHighlight(chapters, target.id),
      };

/**
 * Where this book should open, or `undefined` until the answer is in — which
 * the caller must wait for rather than boot without, because a navigator takes
 * its initial position once, at construction.
 */
export const useReaderLanding = (
  bookId: number,
  target: ReaderTarget | null,
  chapters: ChapterWithHighlights[] | undefined
): ReaderLanding | undefined => {
  const readingPosition = useGetReadingPosition(bookId, {
    query: { ...LANDING_QUERY, enabled: target === null },
  });
  const jump = useGetHighlightLocator(target?.kind === 'highlight' ? target.id : 0, {
    query: { ...LANDING_QUERY, enabled: target?.kind === 'highlight' },
  });
  const citedRange = target?.kind === 'citedRange' ? target : null;
  const rangeLocator = useGetRangeLocator(
    bookId,
    { start_xpoint: citedRange?.startXpoint ?? '', end_xpoint: citedRange?.endXpoint ?? '' },
    { query: { ...LOCATORS_QUERY, enabled: citedRange !== null } }
  );
  const landingNow = (): ReaderLanding | undefined => {
    if (target === null) {
      return readingPosition.isPending ? undefined : landingFrom(readingPosition.data);
    }
    if (target.kind === 'citedRange') {
      return rangeLocator.isPending ? undefined : citedRangeLanding(rangeLocator.data);
    }
    // A highlight and a chapter both want the book's chapters: they are what the
    // jump falls back to, and for a chapter they are the jump itself.
    if (chapters === undefined || (target.kind === 'highlight' && jump.isPending)) return undefined;
    return jumpFrom(target, chapters, jump.data);
  };
  const answer = landingNow();

  // Latched during render rather than in an effect, which would let the
  // un-latched answer reach the boot first. The query behind it is live, and a
  // refetch that reached the boot would rebuild the navigator and throw the
  // reader back to where they opened the book.
  const [landed, setLanded] = useState<ReaderLanding | undefined>(undefined);
  if (landed === undefined && answer !== undefined) setLanded(answer);
  return landed;
};
