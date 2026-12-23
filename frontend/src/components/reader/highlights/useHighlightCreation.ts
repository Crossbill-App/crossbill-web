import {
  createHighlight,
  getGetBookHighlightLocatorsQueryKey,
  getGetBookHighlightLocatorsQueryOptions,
  getHighlightLocator,
} from '@/api/generated/highlights/highlights.ts';
import type {
  CollectionResponseHighlightLocatorResponse,
  CreatedHighlightResponse,
  HighlightLocatorResponse,
} from '@/api/generated/model';
import type { EbookDecoration, EbookLocator } from '@/components/reader/engine/EbookReader.ts';
import { standInDecoration } from '@/components/reader/highlights/decorations.ts';
import { LOCATORS_QUERY } from '@/components/reader/highlights/highlightLocatorsQuery.ts';
import type { HighlightColor } from '@/components/reader/highlights/highlightPalette.ts';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { useQueryClient } from '@tanstack/react-query';
import { DateTime } from 'luxon';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

const withLocator = (
  cached: CollectionResponseHighlightLocatorResponse,
  item: HighlightLocatorResponse
): CollectionResponseHighlightLocatorResponse => ({
  ...cached,
  items: [
    ...cached.items.filter((candidate) => candidate.highlight_id !== item.highlight_id),
    item,
  ],
});

export interface HighlightCreation {
  /** Passages drawn at once for highlights the server has not yet stored. */
  standIns: EbookDecoration[];
  create: (locator: EbookLocator, color: HighlightColor) => void;
}

/** Highlights made from selections in one book, each drawn before the server has answered. */
export const useHighlightCreation = (bookId: number): HighlightCreation => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { highlightCreated } = useCacheEvents();
  const handleMutationError = useMutationErrorHandler();
  const [standIns, setStandIns] = useState<EbookDecoration[]>([]);
  const sequence = useRef(0);

  const placeLocator = async ({ id, locator }: CreatedHighlightResponse) => {
    try {
      // The response has no Locator for a passage the book already held.
      const item = locator ? { highlight_id: id, locator } : await getHighlightLocator(id);
      const loaded = await queryClient.ensureQueryData(
        getGetBookHighlightLocatorsQueryOptions(bookId, { query: LOCATORS_QUERY })
      );
      queryClient.setQueryData<CollectionResponseHighlightLocatorResponse>(
        getGetBookHighlightLocatorsQueryKey(bookId),
        (cached = loaded) => withLocator(cached, item)
      );
    } catch {
      // A highlight whose Locator cannot be fetched is not drawn, like any with no Locator.
    }
  };

  const create = (locator: EbookLocator, option: HighlightColor) => {
    sequence.current += 1;
    const madeAt = DateTime.now().toISO();
    const standIn = standInDecoration(sequence.current, locator, option.colorCode);
    setStandIns((current) => [...current, standIn]);

    void (async () => {
      try {
        const created = await createHighlight(bookId, {
          locator,
          datetime: madeAt,
          color: option.color,
        });
        await placeLocator(created);
        // Awaited so the stand-in stays until the saved highlight can be drawn.
        await highlightCreated(bookId);
      } catch (error) {
        handleMutationError(t('reader.highlightCreation.failed'), {
          // The words matched in several places or none, and more context settles the first.
          422: t('reader.highlightCreation.passageNotFound'),
          503: t('reader.highlightCreation.fileUnreadable'),
        })(error);
      } finally {
        setStandIns((current) => current.filter((candidate) => candidate !== standIn));
      }
    })();
  };

  return { standIns, create };
};
