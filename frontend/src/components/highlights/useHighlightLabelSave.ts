import {
  useClearBookHighlightLabel,
  useSetBookHighlightLabel,
} from '@/api/generated/highlight-labels/highlight-labels.ts';
import type { LabelableColor } from '@/api/generated/model';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import type { SaveStatusHandle } from '@/hooks/useSaveStatus.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import { useTranslation } from 'react-i18next';

export interface HighlightLabelSave {
  /** True while a save is in flight, so a field can decline to start a second. */
  isSaving: boolean;
  /**
   * Names a colour in the book and drives the marker beside the field. An empty
   * name clears the book's label, so the colour falls back to its global label.
   */
  save: (color: LabelableColor, label: string) => void;
}

export const useHighlightLabelSave = (
  bookId: number,
  saveStatus: SaveStatusHandle
): HighlightLabelSave => {
  const { t } = useTranslation();
  const cache = useCacheEvents();
  const mutationErrorHandler = useMutationErrorHandler();

  const mutation = {
    onSuccess: () => {
      saveStatus.saved();
      cache.highlightLabelsChanged(bookId);
    },
    onError: (error: unknown) => {
      saveStatus.reset();
      mutationErrorHandler(t('components.highlightLabelSave.failed'))(error);
    },
  };
  const setLabel = useSetBookHighlightLabel({ mutation });
  const clearLabel = useClearBookHighlightLabel({ mutation });

  return {
    isSaving: setLabel.isPending || clearLabel.isPending,
    save: (color, label) => {
      saveStatus.saving();
      if (label) setLabel.mutate({ bookId, color, data: { label } });
      else clearLabel.mutate({ bookId, color });
    },
  };
};
