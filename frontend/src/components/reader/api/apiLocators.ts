/**
 * Between the API's locator schemas and the engine's `EbookLocator`.
 *
 * The API says `null` where the seam says `undefined`, and this is the one
 * place that translates.
 */
import type { LocatorSchema, WebReaderLocatorSchema } from '@/api/generated/model';
import type { EbookLocator } from '@/components/reader/engine/EbookReader.ts';

/** The API's locator in the engine's terms, whose absences are `undefined`. */
export const fromWebReaderLocator = (stored: WebReaderLocatorSchema): EbookLocator => ({
  href: stored.href,
  type: stored.type,
  title: stored.title ?? undefined,
  locations: {
    progression: stored.locations?.progression ?? undefined,
    totalProgression: stored.locations?.totalProgression ?? undefined,
    fragments: stored.locations?.fragments ?? undefined,
  },
});

/** A locator the server derived from xpoints, in the engine's terms. */
export const fromLocatorSchema = (locator: LocatorSchema): EbookLocator => ({
  href: locator.href,
  type: locator.type,
  locations: {
    progression: locator.locations.progression ?? undefined,
    cssSelector: locator.locations.cssSelector ?? undefined,
  },
  text: {
    before: locator.text.before ?? undefined,
    highlight: locator.text.highlight ?? undefined,
    after: locator.text.after ?? undefined,
  },
});

/**
 * A Caret's locator, quoting the words after it. It quotes nothing itself, and by its selector
 * alone the engine goes to the start of the element, which can be a page before the Caret.
 */
export const fromCaretLocatorSchema = (caret: LocatorSchema): EbookLocator => ({
  ...fromLocatorSchema(caret),
  text: {
    before: caret.text.before ?? undefined,
    highlight: caret.text.after?.split('\n')[0] || undefined,
  },
});
