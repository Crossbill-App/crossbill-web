import {
  useClearBookHighlightLabel,
  useClearGlobalHighlightLabel,
  useSetBookHighlightLabel,
  useSetGlobalHighlightLabel,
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
   * Names a colour and drives the marker beside the field. An empty name
   * clears the label: a book's colour then falls back to its global label.
   */
  save: (color: LabelableColor, label: string) => void;
}

/** What a label write does when it lands or fails, whichever scope it wrote to. */
const useLabelMutationOptions = (saveStatus: SaveStatusHandle, onSaved: () => void) => {
  const { t } = useTranslation();
  const mutationErrorHandler = useMutationErrorHandler();

  return {
    onSuccess: () => {
      saveStatus.saved();
      onSaved();
    },
    onError: (error: unknown) => {
      saveStatus.reset();
      mutationErrorHandler(t('components.highlightLabelSave.failed'))(error);
    },
  };
};

/** Saves a book's own label for a colour. */
export const useHighlightLabelSave = (
  bookId: number,
  saveStatus: SaveStatusHandle
): HighlightLabelSave => {
  const cache = useCacheEvents();
  const mutation = useLabelMutationOptions(saveStatus, () => cache.highlightLabelsChanged(bookId));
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

/** Saves the global label for a colour: its name in every book that has not named it. */
export const useGlobalHighlightLabelSave = (saveStatus: SaveStatusHandle): HighlightLabelSave => {
  const cache = useCacheEvents();
  const mutation = useLabelMutationOptions(saveStatus, cache.globalHighlightLabelsChanged);
  const setLabel = useSetGlobalHighlightLabel({ mutation });
  const clearLabel = useClearGlobalHighlightLabel({ mutation });

  return {
    isSaving: setLabel.isPending || clearLabel.isPending,
    save: (color, label) => {
      saveStatus.saving();
      if (label) setLabel.mutate({ color, data: { label } });
      else clearLabel.mutate({ color });
    },
  };
};
