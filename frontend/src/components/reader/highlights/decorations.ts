import type { Highlight, HighlightLocatorResponse } from '@/api/generated/model';
import { fromLocatorSchema } from '@/components/reader/api/apiLocators.ts';
import type { EbookDecoration, EbookLocator } from '@/components/reader/engine/EbookReader.ts';
import { DEFAULT_COLOR_CODE } from '@/utils/colorUtils.ts';

// The label palette is saturated enough to carry a chip, and at full strength
// over a paragraph it is a wall rather than a highlight.
const HIGHLIGHT_OPACITY = 0.35;

const wash = (id: string, locator: EbookLocator, colorCode: string): EbookDecoration => ({
  id,
  locator,
  colorCode,
  opacity: HIGHLIGHT_OPACITY,
  style: 'wash',
});

const decorationId = (highlightId: number) => `highlight-${highlightId}`;

const HIGHLIGHT_DECORATION_ID = /^highlight-(\d+)$/;

/** The highlight a drawn decoration stands for, or `null` for one that stands for none. */
export const highlightIdFrom = (decorationId: string): number | null => {
  const match = HIGHLIGHT_DECORATION_ID.exec(decorationId);
  return match ? Number(match[1]) : null;
};

/** A passage drawn as a highlight while the server is still storing it. */
export const standInDecoration = (
  sequence: number,
  locator: EbookLocator,
  colorCode: string
): EbookDecoration => wash(`selection-${sequence}`, locator, colorCode);

/** A passage the engine holds on to, drawn because the browser has stopped showing it selected. */
export const heldPassageDecoration = (locator: EbookLocator): EbookDecoration =>
  wash('held-passage', locator, DEFAULT_COLOR_CODE);

/** The Cited Range the book was opened at: a line, so that it does not pass for a highlight. */
export const citedRangeDecoration = (
  locator: EbookLocator,
  colorCode: string
): EbookDecoration => ({
  id: 'cited-range',
  locator,
  colorCode,
  opacity: 1,
  style: 'underline',
});

const colorCodeFor = (highlight: Highlight): string =>
  highlight.label?.color_code ?? DEFAULT_COLOR_CODE;

/** One book's highlights as the reader draws them: those with a Locator, in their labels' colours. */
export const highlightDecorations = (
  locators: HighlightLocatorResponse[],
  highlights: Highlight[]
): EbookDecoration[] => {
  const byId = new Map(highlights.map((highlight) => [highlight.id, highlight]));
  return locators.flatMap(({ highlight_id, locator }) => {
    const highlight = byId.get(highlight_id);
    // No Locator: its range has no single one, and a guess would mark the wrong words.
    // No highlight: deleted after the locators were fetched, which are never fetched again.
    if (!locator || !highlight) return [];
    return [wash(decorationId(highlight_id), fromLocatorSchema(locator), colorCodeFor(highlight))];
  });
};
