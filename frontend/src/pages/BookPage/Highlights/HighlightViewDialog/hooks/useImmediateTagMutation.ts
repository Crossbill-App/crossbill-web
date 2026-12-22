import type { TagInBook } from '@/api/generated/model';
import { useAddTagToHighlight, useRemoveTagFromHighlight } from '@/api/generated/tags/tags.ts';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useResetOnChange } from '@/hooks/useResetOnChange.ts';
import { useSaveStatus, type SaveStatus } from '@/hooks/useSaveStatus.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { filter, map } from 'lodash';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

export interface UseImmediateTagMutationParams {
  /** Book ID for API calls */
  bookId: number;
  /** Highlight ID for API calls */
  highlightId: number;
  /** Initial tags for the highlight */
  initialTags: TagInBook[];
}

export interface UseImmediateTagMutationReturn {
  /** Whether a mutation is currently processing */
  isProcessing: boolean;
  /** Tags save themselves as they are added or removed; this reports it. */
  saveStatus: SaveStatus;
  /** Current list of tags */
  currentTags: TagInBook[];
  /** Function to update the tag list - handles add/remove mutations */
  updateTagList: (newValue: (TagInBook | string)[]) => Promise<void>;
}

const calculateAddedTags = (current: string[], updated: string[]): string[] => {
  return filter(updated, (name) => !current.includes(name));
};

const calculateRemovedTags = (current: TagInBook[], updated: string[]): TagInBook[] => {
  return filter(current, (tag) => !updated.includes(tag.name));
};

/**
 * Hook for managing immediate tag mutations on highlights
 * Handles adding and removing tags with optimistic updates and error handling
 *
 * @param params - Configuration for the hook
 * @returns Object with processing state, current tags, and update function
 *
 * @example
 * ```tsx
 * const { isProcessing, currentTags, updateTagList } = useImmediateTagMutation({
 *   bookId: 1,
 *   highlightId: 123,
 *   initialTags: highlight.tags,
 *   showSnackbar,
 * });
 * ```
 */
export const useImmediateTagMutation = ({
  bookId,
  highlightId,
  initialTags,
}: UseImmediateTagMutationParams): UseImmediateTagMutationReturn => {
  const { t } = useTranslation();
  const mutationErrorHandler = useMutationErrorHandler();
  const cache = useCacheEvents();
  const [currentTags, setCurrentTags] = useState<TagInBook[]>(initialTags);
  const [isProcessing, setIsProcessing] = useState(false);
  const saveStatus = useSaveStatus();

  useResetOnChange([highlightId, initialTags], () => setCurrentTags(initialTags));

  const addTagMutation = useAddTagToHighlight({
    mutation: {
      onSuccess: (data: { tags: TagInBook[] }) => {
        setCurrentTags(data.tags);
        cache.tagsChanged(bookId);
      },
      onError: mutationErrorHandler(t('highlights.tagMutation.errors.addTag')),
    },
  });

  const removeTagMutation = useRemoveTagFromHighlight({
    mutation: {
      onSuccess: (data: { tags: TagInBook[] }) => {
        setCurrentTags(data.tags);
        cache.tagsChanged(bookId);
      },
      onError: mutationErrorHandler(t('highlights.tagMutation.errors.removeTag')),
    },
  });

  const addTagToHighlight = async (tagName: string) => {
    setIsProcessing(true);
    try {
      await addTagMutation.mutateAsync({
        bookId,
        highlightId,
        data: { name: tagName },
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const removeTagFromHighlight = async (tagId: number) => {
    setIsProcessing(true);
    try {
      await removeTagMutation.mutateAsync({
        bookId,
        highlightId,
        tagId,
      });
    } finally {
      setIsProcessing(false);
    }
  };

  const updateTagList = async (newValue: (TagInBook | string)[]) => {
    const currentTagNames = map(currentTags, (t) => t.name);
    const newTagNames = map(newValue, (v) => (typeof v === 'string' ? v : v.name));

    const addedTags = calculateAddedTags(currentTagNames, newTagNames);
    const removedTags = calculateRemovedTags(currentTags, newTagNames);

    if (addedTags.length === 0 && removedTags.length === 0) return;

    const applyTagChanges = async () => {
      for (const tagName of addedTags) {
        await addTagToHighlight(tagName);
      }

      for (const tag of removedTags) {
        await removeTagFromHighlight(tag.id);
      }
    };
    await saveStatus.track(applyTagChanges()).catch(() => {
      // The mutations' own handlers have already reported it.
    });
  };

  return {
    isProcessing,
    saveStatus: saveStatus.status,
    currentTags,
    updateTagList,
  };
};
