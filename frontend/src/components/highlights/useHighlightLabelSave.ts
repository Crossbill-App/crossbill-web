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

/** Shows a label write as saving until it lands, and reports it if it fails. */
const useLabelWriteTracker = (saveStatus: SaveStatusHandle) => {
  const { t } = useTranslation();
  const mutationErrorHandler = useMutationErrorHandler();

  return (write: Promise<unknown>) => {
    void saveStatus
      .track(write)
      .catch(mutationErrorHandler(t('components.highlightLabelSave.failed')));
  };
};

/** Saves a book's own label for a colour. */
export const useHighlightLabelSave = (
  bookId: number,
  saveStatus: SaveStatusHandle
): HighlightLabelSave => {
  const cache = useCacheEvents();
  const track = useLabelWriteTracker(saveStatus);
  const mutation = { onSuccess: () => cache.highlightLabelsChanged(bookId) };
  const setLabel = useSetBookHighlightLabel({ mutation });
  const clearLabel = useClearBookHighlightLabel({ mutation });

  return {
    isSaving: setLabel.isPending || clearLabel.isPending,
    save: (color, label) =>
      track(
        label
          ? setLabel.mutateAsync({ bookId, color, data: { label } })
          : clearLabel.mutateAsync({ bookId, color })
      ),
  };
};

/** Saves the global label for a colour: its name in every book that has not named it. */
export const useGlobalHighlightLabelSave = (saveStatus: SaveStatusHandle): HighlightLabelSave => {
  const cache = useCacheEvents();
  const track = useLabelWriteTracker(saveStatus);
  const mutation = { onSuccess: cache.globalHighlightLabelsChanged };
  const setLabel = useSetGlobalHighlightLabel({ mutation });
  const clearLabel = useClearGlobalHighlightLabel({ mutation });

  return {
    isSaving: setLabel.isPending || clearLabel.isPending,
    save: (color, label) =>
      track(
        label ? setLabel.mutateAsync({ color, data: { label } }) : clearLabel.mutateAsync({ color })
      ),
  };
};
