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

/** A highlight's locator in the engine's terms. */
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
