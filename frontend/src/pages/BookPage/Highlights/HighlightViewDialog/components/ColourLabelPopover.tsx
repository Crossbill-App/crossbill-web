import { useGetBookHighlightLabels } from '@/api/generated/highlight-labels/highlight-labels.ts';
import { useChangeHighlightColor } from '@/api/generated/highlights/highlights.ts';
import { LabelNameField } from '@/components/highlights/LabelNameField.tsx';
import { useHighlightLabelSave } from '@/components/highlights/useHighlightLabelSave.ts';
import { ColorSwatchPicker } from '@/components/inputs/ColorSwatchPicker.tsx';
import { SavedIndicator } from '@/components/SavedIndicator.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useResetOnChange } from '@/hooks/useResetOnChange.ts';
import { useSaveStatus } from '@/hooks/useSaveStatus.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import {
  COLOR_OPTIONS,
  colorName,
  isLabelableColor,
  type ColorOption,
} from '@/utils/colorUtils.ts';
import { Box, Divider, Popover, Typography } from '@mui/material';
import { useEffect, useRef, useState, type MutableRefObject } from 'react';
import { useTranslation } from 'react-i18next';

/** The nine colours KOReader draws with, the ones a highlight can be marked in. */
const LABELABLE_COLOR_OPTIONS: readonly ColorOption[] = COLOR_OPTIONS.filter(
  (option) => option.color
);

/** The swatch standing for a KOReader colour, which is how the picker marks it chosen. */
const swatchFor = (color: string): string | null =>
  LABELABLE_COLOR_OPTIONS.find((option) => option.color === color)?.value ?? null;

interface ColourLabelContentProps {
  bookId: number;
  highlightId: number;
  /** The colour the highlight is drawn in, by the name KOReader stores. */
  color: string;
  submitRef: MutableRefObject<(() => void) | null>;
  onClose: () => void;
}

const ColourLabelContent = ({
  bookId,
  highlightId,
  color,
  submitRef,
  onClose,
}: ColourLabelContentProps) => {
  const { t } = useTranslation();
  const cache = useCacheEvents();
  const mutationErrorHandler = useMutationErrorHandler();
  const saveStatus = useSaveStatus();

  // The book's own label is what the field edits. The label the highlight wears
  // may be the global one, which this book can override but not clear.
  const { data } = useGetBookHighlightLabels(bookId);
  const inBook = data?.items.find((candidate) => candidate.color === color);
  const bookLabel = inBook?.label || '';
  const [labelText, setLabelText] = useState(bookLabel);

  // The field follows the colour the highlight has just been moved to, whose
  // label is another one's. Reset rather than remounted: a popover rebuilt under
  // the reader mid-edit reads as a second one opening on top of the first.
  useResetOnChange([color, bookLabel], () => setLabelText(bookLabel));

  const labelSave = useHighlightLabelSave(bookId, saveStatus);

  const colorMutation = useChangeHighlightColor({
    mutation: {
      onSuccess: () => {
        saveStatus.saved();
        cache.highlightColorChanged(bookId);
      },
      onError: (error: unknown) => {
        saveStatus.reset();
        mutationErrorHandler(t('highlights.colourLabelPopover.errors.changeColour'))(error);
      },
    },
  });

  const handleLabelSubmit = () => {
    if (labelSave.isSaving || !inBook || !isLabelableColor(color)) return;
    const trimmed = labelText.trim();
    if (trimmed !== bookLabel) labelSave.save(color, trimmed);
  };

  // Expose submit to the outer Popover so it can call it before closing
  useEffect(() => {
    submitRef.current = handleLabelSubmit;
  });

  const handleColorChange = (swatch: string) => {
    const chosen = LABELABLE_COLOR_OPTIONS.find((option) => option.value === swatch)?.color;
    if (!chosen || chosen === color) return;
    saveStatus.saving();
    // No drawing style is sent, so the server keeps the one the highlight has.
    colorMutation.mutate({ bookId, highlightId, data: { color: chosen } });
  };

  const labelFor = t('highlights.colourLabelPopover.labelFor', { colour: colorName(color) });

  return (
    <Box sx={{ p: 2, width: 300 }}>
      <Typography variant="subtitle2" sx={{ fontWeight: 600, mb: 1 }}>
        {t('highlights.colourLabelPopover.title')}
      </Typography>
      <ColorSwatchPicker
        label={t('common.labels.highlightColour')}
        colors={LABELABLE_COLOR_OPTIONS}
        value={swatchFor(color)}
        onChange={handleColorChange}
      />

      <Divider sx={{ my: 2 }} />

      <Typography variant="subtitle2" sx={{ fontWeight: 600, mb: 1 }}>
        {labelFor}
      </Typography>
      <LabelNameField
        color={color}
        bookLabel={bookLabel}
        globalLabel={inBook?.global_label}
        value={labelText}
        onChange={setLabelText}
        onBlur={handleLabelSubmit}
        onEnter={() => {
          handleLabelSubmit();
          onClose();
        }}
        ariaLabel={labelFor}
      />
      <SavedIndicator status={saveStatus.status} />
    </Box>
  );
};

interface ColourLabelPopoverProps {
  anchorEl: HTMLElement | null;
  open: boolean;
  onClose: () => void;
  bookId: number;
  highlightId: number;
  color: string;
}

/** Picks a highlight's colour and edits its book's label for that colour. */
export const ColourLabelPopover = ({
  anchorEl,
  open,
  onClose,
  bookId,
  highlightId,
  color,
}: ColourLabelPopoverProps) => {
  const submitRef = useRef<(() => void) | null>(null);

  const handleClose = () => {
    submitRef.current?.();
    onClose();
  };

  return (
    <Popover
      open={open}
      anchorEl={anchorEl}
      onClose={handleClose}
      anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
      transformOrigin={{ vertical: 'top', horizontal: 'left' }}
    >
      {open && (
        <ColourLabelContent
          bookId={bookId}
          highlightId={highlightId}
          color={color}
          submitRef={submitRef}
          onClose={onClose}
        />
      )}
    </Popover>
  );
};
