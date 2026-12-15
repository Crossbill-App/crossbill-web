import type { ContentType } from '@/api/generated/model';
import { useRelatedContentSuspense } from '@/api/generated/semantic/semantic.ts';
import { mergeSearchRows, type GlobalSearchRow } from '@/components/search/globalSearchRows.ts';
import { useMemo } from 'react';

interface UseRelatedContentOptions {
  contentType: ContentType;
  contentId: number;
  limit?: number;
}

/**
 * Per content type on the way in, and the length of the merged strip on the
 * way out — the endpoint ranks each type separately, so asking for ten of each
 * is what makes a merged top ten able to draw on all three.
 */
const DEFAULT_LIMIT = 10;

/**
 * Content semantically related to one subject, as a single ranked list.
 *
 * One list rather than a strip per content type: cosine similarity is one
 * scale for highlights, notes and digests, so the best matches for a subject
 * are simply the best matches. Splitting them by type also gave each type its
 * own floor to clear, which emptied the note strip on most subjects while the
 * merged page it belonged in was full.
 *
 * Weak matches never arrive — the endpoint holds the floor — so an empty
 * list means the subject has no strong neighbours, not that filtering ate
 * them. Suspends until the ranking arrives.
 */
export const useRelatedContent = ({
  contentType,
  contentId,
  limit = DEFAULT_LIMIT,
}: UseRelatedContentOptions): GlobalSearchRow[] => {
  const { data } = useRelatedContentSuspense({
    content_id: contentId,
    content_type: contentType,
    limit,
  });

  return useMemo(() => mergeSearchRows(data).slice(0, limit), [data, limit]);
};
