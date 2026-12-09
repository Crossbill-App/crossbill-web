import { useChangeHighlightColor } from '@/api/generated/highlights/highlights.ts';
import { useHighlightLabelSave } from '@/components/highlights/useHighlightLabelSave.ts';
import { ColorSwatchPicker } from '@/components/inputs/ColorSwatchPicker.tsx';
import { SavedIndicator } from '@/components/SavedIndicator.tsx';
import { useMutationErrorHandler } from '@/hooks/useMutationErrorHandler.ts';
import { useResetOnChange } from '@/hooks/useResetOnChange.ts';
import { useSaveStatus } from '@/hooks/useSaveStatus.ts';
import { useCacheEvents } from '@/lib/cacheEvents.ts';
import {
  deviceColorName,
  isLabelableColor,
  LABEL_COLORS,
  type ColorOption,
} from '@/utils/colorUtils.ts';
import { Box, Divider, Popover, TextField, Typography } from '@mui/material';
import { useEffect, useRef, useState, type MutableRefObject } from 'react';
import { useTranslation } from 'react-i18next';

/** The nine colours KOReader draws with, the ones a highlight can be marked in. */
const DEVICE_COLOR_OPTIONS: readonly ColorOption[] = LABEL_COLORS.filter(
  (option) => option.device_color
);

/** The swatch standing for a KOReader colour, which is how the picker marks it chosen. */
const deviceColorSwatch = (device_color: string): string | null =>
  DEVICE_COLOR_OPTIONS.find((option) => option.device_color === device_color)?.value ?? null;

interface HighlightStyleContentProps {
  bookId: number;
  highlightId: number;
  /** The colour the highlight is drawn in, by the name KOReader stores. */
  color: string;
  currentLabel?: string | null;
  submitRef: MutableRefObject<(() => void) | null>;
  onClose: () => void;
}

const HighlightStyleContent = ({
  bookId,
  highlightId,
  color,
  currentLabel,
  submitRef,
  onClose,
}: HighlightStyleContentProps) => {
  const { t } = useTranslation();
  const cache = useCacheEvents();
  const mutationErrorHandler = useMutationErrorHandler();
  const [labelText, setLabelText] = useState(currentLabel || '');
  const saveStatus = useSaveStatus();

  // The field follows the colour the highlight has just been moved to, whose
  // label is another one's. Reset rather than remounted: a popover rebuilt under
  // the reader mid-edit reads as a second one opening on top of the first.
  useResetOnChange([color], () => setLabelText(currentLabel || ''));

  const labelSave = useHighlightLabelSave(bookId, saveStatus);

  const colorMutation = useChangeHighlightColor({
    mutation: {
      onSuccess: () => {
        saveStatus.saved();
        cache.highlightColorChanged(bookId);
      },
      onError: (error: unknown) => {
        saveStatus.reset();
        mutationErrorHandler(t('highlights.stylePopover.errors.changeColour'))(error);
      },
    },
  });

  const handleLabelSubmit = () => {
    if (labelSave.isSaving || !isLabelableColor(color)) return;
    const trimmed = labelText.trim();
    if (trimmed !== (currentLabel || '')) labelSave.save(color, trimmed);
  };

  // Expose submit to the outer Popover so it can call it before closing
  useEffect(() => {
    submitRef.current = handleLabelSubmit;
  });

  const handleDeviceColorChange = (swatch: string) => {
    const chosen = DEVICE_COLOR_OPTIONS.find((option) => option.value === swatch)?.device_color;
    if (!chosen || chosen === color) return;
    saveStatus.saving();
    // No drawer is sent, so the server keeps the one the highlight has.
    colorMutation.mutate({ bookId, highlightId, data: { device_color: chosen } });
  };

  return (
    <Box sx={{ p: 2, width: 300 }}>
      <Typography variant="subtitle2" sx={{ fontWeight: 600, mb: 1 }}>
        {t('highlights.stylePopover.title')}
      </Typography>
      <ColorSwatchPicker
        label={t('common.labels.highlightColour')}
        colors={DEVICE_COLOR_OPTIONS}
        value={deviceColorSwatch(color)}
        onChange={handleDeviceColorChange}
      />

      <Divider sx={{ my: 2 }} />

      <Typography variant="subtitle2" sx={{ fontWeight: 600, mb: 1 }}>
        {t('highlights.stylePopover.labelFor', { colour: deviceColorName(color) })}
      </Typography>
      <TextField
        value={labelText}
        onChange={(e) => setLabelText(e.target.value)}
        onBlur={handleLabelSubmit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault();
            handleLabelSubmit();
            onClose();
          }
        }}
        disabled={!isLabelableColor(color)}
        placeholder={t('common.placeholders.labelName')}
        size="small"
        fullWidth
      />
      <SavedIndicator status={saveStatus.status} />
    </Box>
  );
};

interface HighlightStylePopoverProps {
  anchorEl: HTMLElement | null;
  open: boolean;
  onClose: () => void;
  bookId: number;
  highlightId: number;
  color: string;
  currentLabel?: string | null;
}

/** What a highlight is drawn with: its own colour, and the name of that colour. */
export const HighlightStylePopover = ({
  anchorEl,
  open,
  onClose,
  bookId,
  highlightId,
  color,
  currentLabel,
}: HighlightStylePopoverProps) => {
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
        <HighlightStyleContent
          bookId={bookId}
          highlightId={highlightId}
          color={color}
          currentLabel={currentLabel}
          submitRef={submitRef}
          onClose={onClose}
        />
      )}
    </Popover>
  );
};
